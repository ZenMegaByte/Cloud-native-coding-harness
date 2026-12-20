mod docker;
mod kubernetes;

use std::{env, io, net::SocketAddr, sync::Arc, time::Duration};

use subtle::ConstantTimeEq;
use tokio::{
    net::TcpListener,
    sync::{Semaphore, mpsc, watch},
    time::{interval, timeout},
};
use tokio_stream::wrappers::{ReceiverStream, TcpListenerStream};
use tonic::{
    Request, Response, Status, service::interceptor::InterceptedService, transport::Server,
};

use self::{docker::DockerSandbox, kubernetes::KubernetesSandbox};

mod proto {
    tonic::include_proto!("prprdk.executor.v1");
}

use proto::{
    ExecuteEvent, ExecuteRequest, ExecutionExit,
    execute_event::Event,
    executor_server::{Executor, ExecutorServer},
};

const GRPC_ADDR: &str = "PRPRDK_EXECUTOR_GRPC_ADDR";
const GRPC_TOKEN: &str = "PRPRDK_EXECUTOR_GRPC_TOKEN";
const MAX_EXECUTIONS: u32 = 4;

pub(crate) struct ExecutionSettings {
    addr: SocketAddr,
    token: String,
}

impl ExecutionSettings {
    pub(crate) fn from_env() -> io::Result<Option<Self>> {
        let Some(value) = env::var_os(GRPC_ADDR) else {
            return Ok(None);
        };
        let addr: SocketAddr = value
            .to_str()
            .and_then(|value| value.parse().ok())
            .ok_or_else(|| {
                io::Error::other(format!("{GRPC_ADDR} must be a loopback socket address"))
            })?;
        if !addr.ip().is_loopback() {
            return Err(io::Error::other(format!("{GRPC_ADDR} must be loopback")));
        }
        let token = env::var(GRPC_TOKEN).unwrap_or_default();
        if token.len() != 64 || !token.bytes().all(|byte| byte.is_ascii_hexdigit()) {
            return Err(io::Error::other(format!(
                "{GRPC_TOKEN} must contain 64 hex digits"
            )));
        }
        Ok(Some(Self { addr, token }))
    }
}

#[derive(Clone)]
enum Sandbox {
    Docker(DockerSandbox),
    Kubernetes(KubernetesSandbox),
}

impl Sandbox {
    async fn initialize() -> Result<Self, Status> {
        match env::var("PRPRDK_EXECUTOR_BACKEND").as_deref() {
            Ok("docker") | Err(env::VarError::NotPresent) => {
                DockerSandbox::initialize().await.map(Self::Docker)
            }
            Ok("kubernetes") => KubernetesSandbox::initialize().map(Self::Kubernetes),
            _ => Err(Status::failed_precondition("Unknown executor backend")),
        }
    }

    async fn run(
        &self,
        name: &str,
        argv: &[String],
        seconds: u32,
        sender: &mpsc::Sender<Result<ExecuteEvent, Status>>,
    ) -> Result<i32, Status> {
        match self {
            Self::Docker(engine) => engine.run(name, argv, seconds, sender).await,
            Self::Kubernetes(engine) => engine.run(name, argv, seconds, sender).await,
        }
    }

    async fn remove(&self, name: &str) -> Result<(), Status> {
        match self {
            Self::Docker(engine) => engine.remove(name).await,
            Self::Kubernetes(engine) => engine.remove(name).await,
        }
    }

    async fn reconcile(&self) {
        // Kubernetes enforces activeDeadlineSeconds and TTL after completion.
        if let Self::Docker(engine) = self {
            engine.reconcile().await;
        }
    }
}

pub(crate) struct ExecutionServer {
    listener: TcpListener,
    token: String,
    sandbox: Sandbox,
}

impl ExecutionServer {
    pub(crate) async fn bind(settings: ExecutionSettings) -> io::Result<Self> {
        let sandbox = Sandbox::initialize().await.map_err(io::Error::other)?;
        let listener = TcpListener::bind(settings.addr).await?;
        let address = listener.local_addr()?;
        tracing::info!(event = "executor.grpc_ready", grpc_addr = %address, "Execution API ready");
        Ok(Self {
            listener,
            token: settings.token,
            sandbox,
        })
    }

    pub(crate) async fn serve(self, shutdown: watch::Receiver<bool>) -> io::Result<()> {
        let slots = Arc::new(Semaphore::new(MAX_EXECUTIONS as usize));
        let expected = format!("Bearer {}", self.token);
        let service = InterceptedService::new(
            ExecutorServer::new(Execution {
                sandbox: self.sandbox.clone(),
                slots: slots.clone(),
                shutdown: shutdown.clone(),
            })
            .max_decoding_message_size(132 * 1024),
            move |request: Request<()>| {
                let accepted = request
                    .metadata()
                    .get("authorization")
                    .is_some_and(|value| bool::from(value.as_bytes().ct_eq(expected.as_bytes())));
                if accepted {
                    Ok(request)
                } else {
                    Err(Status::unauthenticated("Execution authorization required"))
                }
            },
        );
        let server = Server::builder()
            .add_service(service)
            .serve_with_incoming_shutdown(
                TcpListenerStream::new(self.listener),
                stopping(shutdown.clone()),
            );
        let reconcile = async {
            let mut ticks = interval(Duration::from_secs(20));
            loop {
                tokio::select! {
                    _ = stopping(shutdown.clone()) => break,
                    _ = ticks.tick() => self.sandbox.reconcile().await,
                }
            }
        };
        tokio::pin!(server);
        let result = tokio::select! {
            result = &mut server => result,
            () = reconcile => server.await,
        };
        let _drained = slots.acquire_many_owned(MAX_EXECUTIONS).await;
        result.map_err(io::Error::other)
    }
}

#[derive(Clone)]
struct Execution {
    sandbox: Sandbox,
    slots: Arc<Semaphore>,
    shutdown: watch::Receiver<bool>,
}

#[tonic::async_trait]
impl Executor for Execution {
    type ExecuteStream = ReceiverStream<Result<ExecuteEvent, Status>>;

    async fn execute(
        &self,
        request: Request<ExecuteRequest>,
    ) -> Result<Response<Self::ExecuteStream>, Status> {
        let request = request.into_inner();
        let argv = validated_arguments(request.argv)?;
        let seconds = match request.timeout_seconds {
            0 => 30,
            seconds @ 1..=60 => seconds,
            _ => return Err(Status::invalid_argument("Timeout cannot exceed 60 seconds")),
        };
        if *self.shutdown.borrow() {
            return Err(Status::unavailable("Executor is shutting down"));
        }
        let slot = self
            .slots
            .clone()
            .try_acquire_owned()
            .map_err(|_| Status::resource_exhausted("All execution slots are occupied"))?;
        let (sender, receiver) = mpsc::channel(16);
        let sandbox = self.sandbox.clone();
        let shutdown = self.shutdown.clone();
        tokio::spawn(async move {
            let name = format!("prprdk-sandbox-{}", uuid::Uuid::new_v4());
            let result = tokio::select! {
                _ = sender.closed() => None,
                _ = stopping(shutdown) => Some(Err(Status::cancelled("Executor is shutting down"))),
                result = timeout(Duration::from_secs(seconds.into()), sandbox.run(&name, &argv, seconds, &sender)) => {
                    Some(match result {
                        Ok(result) => result.map(|code| ExecutionExit { code, timed_out: false }),
                        Err(_) => Ok(ExecutionExit { code: 124, timed_out: true }),
                    })
                }
            };
            let cleanup = sandbox.remove(&name).await;
            drop(slot);
            if let Some(result) = result {
                let result = cleanup.and(result).map(|exit| ExecuteEvent {
                    event: Some(Event::Exit(exit)),
                });
                let _ = timeout(Duration::from_secs(2), sender.send(result)).await;
            }
        });
        Ok(Response::new(ReceiverStream::new(receiver)))
    }
}

async fn stopping(mut shutdown: watch::Receiver<bool>) {
    let _ = shutdown.wait_for(|stopped| *stopped).await;
}

fn validated_arguments(mut argv: Vec<String>) -> Result<Vec<String>, Status> {
    if argv.is_empty()
        || argv.len() > 32
        || argv
            .iter()
            .any(|arg| arg.len() > 4096 || arg.contains('\0'))
    {
        return Err(Status::invalid_argument(
            "Expected 1–32 arguments with at most 4096 bytes each",
        ));
    }
    argv[0] = match argv[0].as_str() {
        "echo" => "/bin/echo",
        "sleep" => "/bin/sleep",
        "true" => "/bin/true",
        "false" => "/bin/false",
        "id" => "/bin/id",
        "cat" => "/bin/cat",
        _ => {
            return Err(Status::permission_denied(
                "Executable is outside the sandbox allowlist",
            ));
        }
    }
    .into();
    Ok(argv)
}
