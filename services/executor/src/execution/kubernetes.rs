//! One single-use Job per authorized request, restricted to the sandbox namespace.
use std::{env, process::Stdio, time::Duration};

use serde_json::{Value, json};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    process::Command,
    sync::mpsc,
    time::{sleep, timeout},
};
use tonic::Status;

use super::proto::{ExecuteEvent, execute_event::Event};

const MAX_OUTPUT: usize = 1024 * 1024;

#[derive(Clone)]
pub(super) struct KubernetesSandbox {
    namespace: String,
}

fn job(name: &str, argv: &[String], seconds: u32) -> Value {
    // Kubernetes expands $(VAR) even with an exec-form command. Escape each dollar.
    let command: Vec<_> = argv.iter().map(|arg| arg.replace('$', "$$")).collect();
    json!({
        "apiVersion":"batch/v1", "kind":"Job",
        "metadata":{"name":name},
        "spec":{
            "backoffLimit":0, "activeDeadlineSeconds":seconds,
            "ttlSecondsAfterFinished":60,
            "template":{
                "metadata":{"labels":{"app":"prprdk-sandbox"}},
                "spec":{
                    "restartPolicy":"Never", "terminationGracePeriodSeconds":1,
                    "automountServiceAccountToken":false, "enableServiceLinks":false,
                    "securityContext":{"runAsNonRoot":true,"runAsUser":65534,"runAsGroup":65534,
                        "seccompProfile":{"type":"RuntimeDefault"}},
                    "containers":[{
                        "name":"sandbox","image":"busybox:1.37.0","imagePullPolicy":"Never",
                        "command":command,
                        "securityContext":{"allowPrivilegeEscalation":false,
                            "readOnlyRootFilesystem":true,"capabilities":{"drop":["ALL"]}},
                        "resources":{
                            "requests":{"cpu":"50m","memory":"16Mi","ephemeral-storage":"8Mi"},
                            "limits":{"cpu":"500m","memory":"64Mi","ephemeral-storage":"16Mi"}
                        }
                    }]
                }
            }
        }
    })
}

fn unavailable(_: impl std::fmt::Display) -> Status {
    Status::unavailable("Kubernetes sandbox operation failed")
}

impl KubernetesSandbox {
    pub(super) fn initialize() -> Result<Self, Status> {
        let namespace = env::var("PRPRDK_SANDBOX_NAMESPACE").unwrap_or_default();
        if !namespace.ends_with("-sandbox")
            || namespace.len() > 63
            || !namespace
                .bytes()
                .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
        {
            return Err(Status::failed_precondition(
                "Dedicated sandbox namespace required",
            ));
        }
        Ok(Self { namespace })
    }

    fn command(&self, args: &[&str]) -> Command {
        let mut command = Command::new("kubectl");
        command
            .args([
                "--namespace",
                &self.namespace,
                "--cache-dir=/tmp/kube-cache",
            ])
            .args(args)
            .kill_on_drop(true)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        command
    }

    async fn request(&self, args: &[&str], body: Option<Value>) -> Result<Vec<u8>, Status> {
        let mut command = self.command(args);
        command.arg("--request-timeout=5s");
        if body.is_some() {
            command.stdin(Stdio::piped());
        }
        let mut child = command.spawn().map_err(unavailable)?;
        if let Some(value) = body {
            let mut input = child.stdin.take().ok_or_else(|| unavailable("stdin"))?;
            input
                .write_all(value.to_string().as_bytes())
                .await
                .map_err(unavailable)?;
        }
        let output = child.wait_with_output().await.map_err(unavailable)?;
        if !output.status.success() {
            return Err(unavailable(output.status));
        }
        Ok(output.stdout)
    }

    pub(super) async fn run(
        &self,
        name: &str,
        argv: &[String],
        seconds: u32,
        sender: &mpsc::Sender<Result<ExecuteEvent, Status>>,
    ) -> Result<i32, Status> {
        self.request(&["create", "-f", "-"], Some(job(name, argv, seconds)))
            .await?;
        let selector = format!("batch.kubernetes.io/job-name={name}");
        let pod = loop {
            let bytes = self
                .request(&["get", "pods", "-l", &selector, "-o", "json"], None)
                .await?;
            let pods: Value = serde_json::from_slice(&bytes).map_err(unavailable)?;
            if let Some(pod) = pods["items"][0]["metadata"]["name"].as_str() {
                break pod.to_owned();
            }
            sleep(Duration::from_millis(250)).await;
        };
        // The kubelet's log API supplies a merged stream. Keep diagnostics from
        // kubectl itself out of the caller's output.
        let mut child = self
            .command(&["logs", "-f", &pod, "--pod-running-timeout=30s"])
            .spawn()
            .map_err(unavailable)?;
        let mut logs = child.stdout.take().ok_or_else(|| unavailable("stdout"))?;
        let mut buffer = [0; 4096];
        let mut total = 0;
        loop {
            let n = logs.read(&mut buffer).await.map_err(unavailable)?;
            if n == 0 {
                break;
            }
            total += n;
            if total > MAX_OUTPUT {
                return Err(Status::resource_exhausted("Sandbox output exceeded 1 MiB"));
            }
            sender
                .send(Ok(ExecuteEvent {
                    event: Some(Event::Stdout(buffer[..n].to_vec())),
                }))
                .await
                .map_err(|_| Status::cancelled("Client disconnected"))?;
        }
        let status = child.wait().await.map_err(unavailable)?;
        if !status.success() {
            return Err(unavailable(status));
        }
        loop {
            let bytes = self
                .request(&["get", "pod", &pod, "-o", "json"], None)
                .await?;
            let state: Value = serde_json::from_slice(&bytes).map_err(unavailable)?;
            if let Some(code) =
                state["status"]["containerStatuses"][0]["state"]["terminated"]["exitCode"].as_i64()
            {
                return i32::try_from(code).map_err(unavailable);
            }
            sleep(Duration::from_millis(300)).await;
        }
    }

    pub(super) async fn remove(&self, name: &str) -> Result<(), Status> {
        timeout(
            Duration::from_secs(8),
            self.request(
                &[
                    "delete",
                    "job",
                    name,
                    "--cascade=foreground",
                    "--wait=true",
                    "--ignore-not-found=true",
                    "--timeout=6s",
                ],
                None,
            ),
        )
        .await
        .map_err(unavailable)??;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn jobs_are_single_use_unprivileged_and_literal() {
        let job = job("test", &["/bin/echo".into(), "$(TOKEN)".into()], 12);
        let spec = &job["spec"];
        assert_eq!(spec["activeDeadlineSeconds"], 12);
        assert_eq!(spec["backoffLimit"], 0);
        assert_eq!(spec["ttlSecondsAfterFinished"], 60);
        let pod = &spec["template"]["spec"];
        assert_eq!(pod["automountServiceAccountToken"], false);
        assert_eq!(pod["securityContext"]["runAsUser"], 65534);
        let container = &pod["containers"][0];
        assert_eq!(container["command"][1], "$$(TOKEN)");
        assert_eq!(container["securityContext"]["readOnlyRootFilesystem"], true);
        assert_eq!(container["resources"]["limits"]["memory"], "64Mi");
        assert!(pod.get("volumes").is_none());
    }
}
