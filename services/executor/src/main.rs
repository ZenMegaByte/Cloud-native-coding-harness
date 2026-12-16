mod config;
mod daemon;
mod execution;
mod telemetry;

use std::process::ExitCode;

use tracing::level_filters::LevelFilter;

use crate::config::Config;

const SERVICE: &str = env!("CARGO_PKG_NAME");

fn main() -> ExitCode {
    let config = Config::from_env();
    let max_level = config
        .as_ref()
        .map_or(LevelFilter::ERROR, |config| config.log_level);

    tracing::subscriber::with_default(telemetry::subscriber(max_level), || match config {
        Ok(config) => match daemon::run(config) {
            Ok(()) => ExitCode::SUCCESS,
            Err(error) => {
                tracing::error!(
                    event = "executor.daemon_error",
                    service = SERVICE,
                    operation = error.operation,
                    error = %error.source,
                    "Executor stopped with an error"
                );
                ExitCode::FAILURE
            }
        },
        Err(error) => {
            tracing::error!(
                event = "executor.configuration_error",
                service = SERVICE,
                setting = error.setting(),
                error_kind = error.kind(),
                error = %error,
                "Executor configuration rejected"
            );
            ExitCode::FAILURE
        }
    })
}
