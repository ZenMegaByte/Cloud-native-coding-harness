use std::{future::IntoFuture, io, time::Duration};

use axum::{Router, http::header, routing::get};
use tokio::{net::TcpListener, runtime::Builder, sync::watch, time::timeout};

use crate::{
    SERVICE,
    config::Config,
    execution::{ExecutionServer, ExecutionSettings},
};

const SHUTDOWN_GRACE: Duration = Duration::from_secs(5);

#[derive(Debug)]
pub(crate) struct DaemonError {
    pub(crate) operation: &'static str,
    pub(crate) source: io::Error,
}

impl DaemonError {
    fn new(operation: &'static str, source: io::Error) -> Self {
        Self { operation, source }
    }
}

pub(crate) fn run(config: Config) -> Result<(), DaemonError> {
    let runtime = Builder::new_current_thread()
        .enable_io()
        .enable_time()
        .build()
        .map_err(|error| DaemonError::new("initialize_runtime", error))?;
    runtime.block_on(serve(config))
}

async fn serve(config: Config) -> Result<(), DaemonError> {
    let signal = shutdown_signal().map_err(|error| DaemonError::new("register_signal", error))?;
    let listener = TcpListener::bind(config.health_addr)
        .await
        .map_err(|error| DaemonError::new("bind_health_listener", error))?;
    let health_addr = listener
        .local_addr()
        .map_err(|error| DaemonError::new("read_health_address", error))?;
    let execution = match ExecutionSettings::from_env()
        .map_err(|error| DaemonError::new("configure_execution", error))?
    {
        Some(settings) => Some(
            ExecutionServer::bind(settings)
                .await
                .map_err(|error| DaemonError::new("initialize_execution", error))?,
        ),
        None => None,
    };
    let grace = if execution.is_some() {
        Duration::from_secs(15)
    } else {
        SHUTDOWN_GRACE
    };
    let router = Router::new().route(
        "/health",
        get(|| async {
            (
                [(header::CONTENT_TYPE, "application/json")],
                r#"{"status":"ok"}"#,
            )
        }),
    );

    tracing::info!(
        event = "executor.startup",
        service = SERVICE,
        log_level = %config.log_level,
        %health_addr,
        "Executor health listener ready"
    );

    let (shutdown_tx, shutdown_rx) = watch::channel(false);
    let mut http_shutdown = shutdown_rx.clone();
    let server = async {
        let health = async {
            axum::serve(listener, router)
                .with_graceful_shutdown(async move {
                    let _ = http_shutdown.wait_for(|stopped| *stopped).await;
                })
                .into_future()
                .await
                .map_err(|error| DaemonError::new("serve_health", error))
        };
        let grpc = async {
            if let Some(execution) = execution {
                execution
                    .serve(shutdown_rx)
                    .await
                    .map_err(|error| DaemonError::new("serve_execution", error))?;
            }
            Ok(())
        };
        tokio::try_join!(health, grpc)?;
        Ok(())
    };
    tokio::pin!(server);

    let result = tokio::select! {
        result = &mut server => result,
        signal = signal => {
            tracing::info!(
                event = "executor.shutdown_started",
                service = SERVICE,
                signal,
                "Executor received a shutdown signal"
            );
            let _ = shutdown_tx.send(true);
            timeout(grace, &mut server)
                .await
                .map_err(|error| {
                    DaemonError::new("drain_connections", io::Error::new(io::ErrorKind::TimedOut, error))
                })?
        }
    };
    result?;
    tracing::info!(
        event = "executor.shutdown_complete",
        service = SERVICE,
        "Executor stopped"
    );
    Ok(())
}

#[cfg(unix)]
fn shutdown_signal() -> io::Result<impl Future<Output = &'static str>> {
    use tokio::signal::unix::{SignalKind, signal};

    let mut interrupt = signal(SignalKind::interrupt())?;
    let mut terminate = signal(SignalKind::terminate())?;
    Ok(async move {
        tokio::select! {
            _ = interrupt.recv() => "SIGINT",
            _ = terminate.recv() => "SIGTERM",
        }
    })
}

#[cfg(windows)]
fn shutdown_signal() -> io::Result<impl Future<Output = &'static str>> {
    use tokio::signal::windows::{ctrl_break, ctrl_c};

    let mut interrupt = ctrl_c()?;
    let mut terminate = ctrl_break()?;
    Ok(async move {
        tokio::select! {
            _ = interrupt.recv() => "CTRL_C",
            _ = terminate.recv() => "CTRL_BREAK",
        }
    })
}
