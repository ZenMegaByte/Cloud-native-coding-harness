use std::{
    io::Read,
    net::TcpListener,
    process::{Child, Command, ExitStatus, Stdio},
    thread,
    time::{Duration, Instant},
};

use serde_json::Value;

const LOG_LEVEL_ENV: &str = "PRPRDK_EXECUTOR_LOG_LEVEL";
const HEALTH_ADDR_ENV: &str = "PRPRDK_EXECUTOR_HEALTH_ADDR";
const TEST_TIMEOUT: Duration = Duration::from_secs(10);

fn executor() -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_prprdk-executor"));
    command
        .env_remove(LOG_LEVEL_ENV)
        .env_remove("PRPRDK_EXECUTOR_GRPC_ADDR")
        .env(HEALTH_ADDR_ENV, "127.0.0.1:0")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    command
}

struct RunningExecutor(Child);

impl RunningExecutor {
    fn wait(&mut self) -> ExitStatus {
        let deadline = Instant::now() + TEST_TIMEOUT;
        loop {
            if let Some(status) = self.0.try_wait().expect("executor process status") {
                return status;
            }
            assert!(Instant::now() < deadline, "executor did not stop");
            thread::sleep(Duration::from_millis(10));
        }
    }
}

impl Drop for RunningExecutor {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn failure_event(command: &mut Command) -> (Value, String) {
    let mut process = RunningExecutor(command.spawn().expect("executor starts"));
    assert_eq!(process.wait().code(), Some(1));
    let mut stderr = String::new();
    process
        .0
        .stderr
        .take()
        .unwrap()
        .read_to_string(&mut stderr)
        .unwrap();
    let mut stdout = Vec::new();
    process
        .0
        .stdout
        .take()
        .unwrap()
        .read_to_end(&mut stdout)
        .unwrap();
    assert!(stdout.is_empty());
    let event: Value = serde_json::from_str(&stderr).expect("valid JSON event");
    assert_eq!(event["level"], "ERROR");
    (event, stderr)
}

#[test]
fn startup_reports_a_health_listener_bind_failure() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let (event, _) =
        failure_event(executor().env(HEALTH_ADDR_ENV, listener.local_addr().unwrap().to_string()));

    assert_eq!(event["fields"]["event"], "executor.daemon_error");
    assert_eq!(event["fields"]["operation"], "bind_health_listener");
}

#[test]
fn invalid_configuration_emits_a_safe_error_and_fails_startup() {
    let invalid_value = "unexpected-value";
    let (event, stderr) = failure_event(executor().env(LOG_LEVEL_ENV, invalid_value));
    assert_eq!(event["fields"]["event"], "executor.configuration_error");
    assert_eq!(event["fields"]["setting"], LOG_LEVEL_ENV);
    assert_eq!(event["fields"]["error_kind"], "invalid_log_level");
    assert!(!stderr.contains(invalid_value));
}

#[test]
fn health_listener_refuses_non_loopback_configuration() {
    let (event, stderr) = failure_event(executor().env(HEALTH_ADDR_ENV, "0.0.0.0:0"));
    assert_eq!(event["fields"]["event"], "executor.configuration_error");
    assert_eq!(event["fields"]["setting"], HEALTH_ADDR_ENV);
    assert_eq!(event["fields"]["error_kind"], "non_loopback_health_address");
    assert!(!stderr.contains("0.0.0.0:0"));
}

#[cfg(unix)]
mod lifecycle {
    use super::*;
    use std::{
        io::{BufRead, BufReader, Write},
        net::{SocketAddr, TcpStream},
        sync::mpsc::{self, Receiver},
    };

    fn wait_for_event(lines: &Receiver<String>, name: &str) -> Value {
        let deadline = Instant::now() + TEST_TIMEOUT;
        loop {
            let line = lines
                .recv_timeout(deadline.saturating_duration_since(Instant::now()))
                .unwrap_or_else(|error| panic!("expected {name} log event: {error}"));
            let event: Value = serde_json::from_str(&line).expect("valid JSON event");
            if event["fields"]["event"] == name {
                return event;
            }
        }
    }

    fn check_lifecycle(signal: &str) {
        let mut process = RunningExecutor(executor().spawn().expect("executor starts"));
        let stderr = process.0.stderr.take().unwrap();
        let (sender, lines) = mpsc::channel();
        let reader = thread::spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                if sender.send(line).is_err() {
                    break;
                }
            }
        });
        let startup = wait_for_event(&lines, "executor.startup");
        assert_eq!(startup["level"], "INFO");
        assert_eq!(startup["fields"]["service"], "prprdk-executor");
        assert_eq!(startup["fields"]["log_level"], "info");
        let address: SocketAddr = startup["fields"]["health_addr"]
            .as_str()
            .unwrap()
            .parse()
            .unwrap();
        assert!(address.ip().is_loopback());

        let mut stream = TcpStream::connect_timeout(&address, TEST_TIMEOUT).unwrap();
        stream.set_read_timeout(Some(TEST_TIMEOUT)).unwrap();
        stream.set_write_timeout(Some(TEST_TIMEOUT)).unwrap();
        stream
            .write_all(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")
            .unwrap();
        let mut response = BufReader::new(stream);
        let mut headers = String::new();
        while !headers.ends_with("\r\n\r\n") {
            assert_ne!(response.read_line(&mut headers).unwrap(), 0);
        }
        assert!(headers.starts_with("HTTP/1.1 200 "));
        assert!(headers.contains("content-type: application/json"));
        const HEALTH_BODY: &[u8] = br#"{"status":"ok"}"#;
        let mut body = [0; HEALTH_BODY.len()];
        response.read_exact(&mut body).unwrap();
        assert_eq!(&body, HEALTH_BODY);
        assert!(process.0.try_wait().unwrap().is_none());

        let status = Command::new("kill")
            .arg(format!("-{signal}"))
            .arg(process.0.id().to_string())
            .status()
            .expect("send shutdown signal");
        assert!(status.success());
        let shutdown = wait_for_event(&lines, "executor.shutdown_started");
        assert_eq!(shutdown["fields"]["signal"], format!("SIG{signal}"));
        wait_for_event(&lines, "executor.shutdown_complete");
        assert!(process.wait().success());
        assert_eq!(response.read(&mut [0]).unwrap(), 0);
        reader.join().unwrap();
    }

    #[test]
    fn serves_health_and_shuts_down_on_sigint() {
        check_lifecycle("INT");
    }

    #[test]
    fn serves_health_and_shuts_down_on_sigterm() {
        check_lifecycle("TERM");
    }
}
