use std::{
    process::{Output, Stdio},
    time::{Duration, SystemTime, UNIX_EPOCH},
};

use tokio::{io::AsyncReadExt, process::Command, sync::mpsc, time::timeout};
use tonic::Status;
use uuid::Uuid;

use super::proto::{ExecuteEvent, execute_event::Event};

const IMAGE: &str = "busybox:1.37.0";
const PREFIX: &str = "prprdk-sandbox-";
const EXPIRY_LABEL: &str = "io.prprdk.sandbox.expires";
const MAX_OUTPUT: usize = 1024 * 1024;
const DOCKER_TIMEOUT: Duration = Duration::from_secs(5);
const MANAGED_LABEL: &str = "io.prprdk.sandbox=managed-v1";

#[derive(Clone)]
pub(super) struct DockerSandbox {
    image_id: String,
}

impl DockerSandbox {
    pub(super) async fn initialize() -> Result<Self, Status> {
        let info = docker_text(&[
            "info",
            "--format",
            "{{.OSType}} {{.MemoryLimit}} {{.SwapLimit}} {{.CPUCfsQuota}} {{.PidsLimit}} {{json .SecurityOptions}}",
        ])
        .await?;
        if !info.starts_with("linux true true true true ")
            || !info.contains("name=seccomp,profile=builtin")
        {
            return Err(Status::failed_precondition(
                "Sandbox requires a Linux Docker engine with memory, swap, CPU, PID and default seccomp support",
            ));
        }
        let image_id = docker_text(&["image", "inspect", "--format", "{{.Id}}", IMAGE])
            .await
            .map_err(|_| {
                Status::failed_precondition("Pull busybox:1.37.0 into the sandbox engine")
            })?;
        if !image_id.starts_with("sha256:") || image_id.len() != 71 {
            return Err(Status::failed_precondition(
                "Docker returned an invalid sandbox image ID",
            ));
        }
        Ok(Self { image_id })
    }

    pub(super) fn container_name() -> String {
        format!("{PREFIX}{}", Uuid::new_v4())
    }

    pub(super) async fn run(
        &self,
        name: &str,
        argv: &[String],
        seconds: u32,
        sender: &mpsc::Sender<Result<ExecuteEvent, Status>>,
    ) -> Result<i32, Status> {
        let expiry = unix_time()?.saturating_add(120);
        let expiry_label = format!("{EXPIRY_LABEL}={expiry}");
        let duration = seconds.to_string();
        let mut args = vec![
            "create",
            "--pull=never",
            "--name",
            name,
            "--label",
            MANAGED_LABEL,
            "--label",
            &expiry_label,
            "--network=none",
            "--ipc=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--init",
            "--pids-limit=32",
            "--memory=64m",
            "--memory-swap=64m",
            "--cpus=0.5",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,nodev,size=8m,mode=1777",
            "--log-driver=none",
            "--entrypoint",
            "/bin/timeout",
            &self.image_id,
            "-s",
            "KILL",
            &duration,
        ];
        args.extend(argv.iter().map(String::as_str));
        docker_text(&args).await?;

        let mut child = Command::new("docker")
            .args(["start", "--attach", name])
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .map_err(|_| Status::unavailable("Could not attach to the sandbox"))?;

        let mut stdout = child.stdout.take().expect("configured stdout pipe");
        let mut stderr = child.stderr.take().expect("configured stderr pipe");
        let (mut out, mut err) = ([0; 4096], [0; 4096]);
        let (mut read_stdout, mut read_stderr) = (true, true);
        let mut total = 0;
        while read_stdout || read_stderr {
            let event = tokio::select! {
                result = stdout.read(&mut out), if read_stdout => {
                    let bytes = result.map_err(|_| Status::unavailable("Could not read sandbox stdout"))?;
                    read_stdout = bytes != 0;
                    read_stdout.then(|| Event::Stdout(out[..bytes].to_vec()))
                }
                result = stderr.read(&mut err), if read_stderr => {
                    let bytes = result.map_err(|_| Status::unavailable("Could not read sandbox stderr"))?;
                    read_stderr = bytes != 0;
                    read_stderr.then(|| Event::Stderr(err[..bytes].to_vec()))
                }
            };
            if let Some(event @ (Event::Stdout(_) | Event::Stderr(_))) = event {
                total += match &event {
                    Event::Stdout(bytes) | Event::Stderr(bytes) => bytes.len(),
                    Event::Exit(_) => unreachable!(),
                };
                if total > MAX_OUTPUT {
                    return Err(Status::resource_exhausted("Sandbox output exceeded 1 MiB"));
                }
                sender
                    .send(Ok(ExecuteEvent { event: Some(event) }))
                    .await
                    .map_err(|_| Status::cancelled("Client disconnected"))?;
            }
        }
        child
            .wait()
            .await
            .map_err(|_| Status::unavailable("Could not wait for the sandbox"))?;
        let state = docker_text(&[
            "inspect",
            "--format",
            "{{.State.Status}} {{.State.ExitCode}}",
            name,
        ])
        .await?;
        state
            .strip_prefix("exited ")
            .and_then(|code| code.parse().ok())
            .ok_or_else(|| Status::unavailable("Sandbox did not finish normally"))
    }

    pub(super) async fn remove(&self, name: &str) -> Result<(), Status> {
        let output = docker_output(&["rm", "--force", name]).await;
        match output {
            Ok(output)
                if output.status.success()
                    || String::from_utf8_lossy(&output.stderr).contains("No such container") =>
            {
                Ok(())
            }
            _ => {
                tracing::warn!(
                    container = name,
                    "Sandbox cleanup will be retried after expiry"
                );
                Err(Status::unavailable(
                    "Sandbox cleanup could not be confirmed",
                ))
            }
        }
    }

    pub(super) async fn reconcile(&self) {
        if self.remove_expired().await.is_err() {
            tracing::warn!("Could not reconcile expired Docker sandboxes");
        }
    }

    async fn remove_expired(&self) -> Result<(), Status> {
        let now = unix_time()?;
        let filter = format!("label={MANAGED_LABEL}");
        let template = format!("{{{{.Names}}}} {{{{.Label \"{EXPIRY_LABEL}\"}}}}");
        let containers =
            docker_text(&["ps", "-a", "--filter", &filter, "--format", &template]).await?;
        for line in containers.lines() {
            if let Some((name, expiry)) = line.split_once(' ')
                && name
                    .strip_prefix(PREFIX)
                    .is_some_and(|id| Uuid::parse_str(id).is_ok())
                && expiry.parse::<u64>().is_ok_and(|expiry| expiry <= now)
            {
                let _ = self.remove(name).await;
            }
        }
        Ok(())
    }
}

fn unix_time() -> Result<u64, Status> {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|elapsed| elapsed.as_secs())
        .map_err(|_| Status::failed_precondition("Host clock precedes Unix epoch"))
}

async fn docker_output(args: &[&str]) -> Result<Output, Status> {
    timeout(
        DOCKER_TIMEOUT,
        Command::new("docker")
            .args(args)
            .stdin(Stdio::null())
            .kill_on_drop(true)
            .output(),
    )
    .await
    .map_err(|_| Status::unavailable("Docker engine did not respond"))?
    .map_err(|_| Status::unavailable("Could not start the Docker CLI"))
}

async fn docker_text(args: &[&str]) -> Result<String, Status> {
    let output = docker_output(args).await?;
    if !output.status.success() {
        return Err(Status::unavailable("Docker engine operation failed"));
    }
    String::from_utf8(output.stdout)
        .map(|text| text.trim().to_owned())
        .map_err(|_| Status::unavailable("Unexpected Docker response"))
}
