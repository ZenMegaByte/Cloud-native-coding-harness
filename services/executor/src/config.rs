use std::{
    env,
    error::Error,
    ffi::OsStr,
    fmt,
    net::{Ipv4Addr, SocketAddr},
};

use tracing::level_filters::LevelFilter;

pub(crate) const LOG_LEVEL_ENV: &str = "PRPRDK_EXECUTOR_LOG_LEVEL";
pub(crate) const HEALTH_ADDR_ENV: &str = "PRPRDK_EXECUTOR_HEALTH_ADDR";

#[derive(Debug, PartialEq, Eq)]
pub(crate) struct Config {
    pub(crate) log_level: LevelFilter,
    pub(crate) health_addr: SocketAddr,
}

impl Config {
    pub(crate) fn from_env() -> Result<Self, ConfigError> {
        let level = env::var_os(LOG_LEVEL_ENV);
        let health_addr = env::var_os(HEALTH_ADDR_ENV);
        Ok(Self {
            log_level: parse_log_level(level.as_deref())?,
            health_addr: parse_health_addr(health_addr.as_deref())?,
        })
    }
}

fn parse_log_level(value: Option<&OsStr>) -> Result<LevelFilter, ConfigError> {
    let Some(value) = value else {
        return Ok(LevelFilter::INFO);
    };

    match value
        .to_str()
        .ok_or(ConfigError::NonUnicode(LOG_LEVEL_ENV))?
    {
        "off" => Ok(LevelFilter::OFF),
        "error" => Ok(LevelFilter::ERROR),
        "warn" => Ok(LevelFilter::WARN),
        "info" => Ok(LevelFilter::INFO),
        "debug" => Ok(LevelFilter::DEBUG),
        "trace" => Ok(LevelFilter::TRACE),
        _ => Err(ConfigError::InvalidLogLevel),
    }
}

fn parse_health_addr(value: Option<&OsStr>) -> Result<SocketAddr, ConfigError> {
    let Some(value) = value else {
        return Ok(SocketAddr::from((Ipv4Addr::LOCALHOST, 8081)));
    };

    let addr: SocketAddr = value
        .to_str()
        .ok_or(ConfigError::NonUnicode(HEALTH_ADDR_ENV))?
        .parse()
        .map_err(|_| ConfigError::InvalidHealthAddr)?;
    if !addr.ip().is_loopback() {
        return Err(ConfigError::NonLoopbackHealthAddr);
    }
    Ok(addr)
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum ConfigError {
    InvalidLogLevel,
    InvalidHealthAddr,
    NonLoopbackHealthAddr,
    NonUnicode(&'static str),
}

impl ConfigError {
    pub(crate) fn setting(&self) -> &'static str {
        match self {
            Self::InvalidLogLevel => LOG_LEVEL_ENV,
            Self::InvalidHealthAddr | Self::NonLoopbackHealthAddr => HEALTH_ADDR_ENV,
            Self::NonUnicode(setting) => setting,
        }
    }

    pub(crate) fn kind(&self) -> &'static str {
        match self {
            Self::InvalidLogLevel => "invalid_log_level",
            Self::InvalidHealthAddr => "invalid_health_address",
            Self::NonLoopbackHealthAddr => "non_loopback_health_address",
            Self::NonUnicode(LOG_LEVEL_ENV) => "non_unicode_log_level",
            Self::NonUnicode(_) => "non_unicode_value",
        }
    }
}

impl fmt::Display for ConfigError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidLogLevel => {
                write!(
                    formatter,
                    "{LOG_LEVEL_ENV} must be off, error, warn, info, debug, or trace"
                )
            }
            Self::InvalidHealthAddr => {
                write!(
                    formatter,
                    "{HEALTH_ADDR_ENV} must be an IP address and port"
                )
            }
            Self::NonLoopbackHealthAddr => {
                write!(
                    formatter,
                    "{HEALTH_ADDR_ENV} must use a loopback IP address"
                )
            }
            Self::NonUnicode(setting) => write!(formatter, "{setting} must be valid UTF-8"),
        }
    }
}

impl Error for ConfigError {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn defaults_to_info_when_unset() {
        assert_eq!(parse_log_level(None).unwrap(), LevelFilter::INFO);
    }

    #[test]
    fn parses_supported_levels() {
        for (value, expected) in [
            ("off", LevelFilter::OFF),
            ("error", LevelFilter::ERROR),
            ("warn", LevelFilter::WARN),
            ("info", LevelFilter::INFO),
            ("debug", LevelFilter::DEBUG),
            ("trace", LevelFilter::TRACE),
        ] {
            assert_eq!(parse_log_level(Some(OsStr::new(value))).unwrap(), expected);
        }
    }

    #[test]
    fn rejects_empty_and_unknown_values() {
        for value in ["", "verbose"] {
            assert_eq!(
                parse_log_level(Some(OsStr::new(value))),
                Err(ConfigError::InvalidLogLevel)
            );
        }
    }

    #[cfg(unix)]
    #[test]
    fn rejects_non_unicode_values() {
        use std::os::unix::ffi::OsStrExt;

        assert_eq!(
            parse_log_level(Some(OsStr::from_bytes(b"\xff"))),
            Err(ConfigError::NonUnicode(LOG_LEVEL_ENV))
        );
        assert_eq!(
            parse_health_addr(Some(OsStr::from_bytes(b"\xff"))),
            Err(ConfigError::NonUnicode(HEALTH_ADDR_ENV))
        );
    }

    #[test]
    fn health_address_defaults_to_ipv4_loopback() {
        assert_eq!(
            parse_health_addr(None).unwrap(),
            SocketAddr::from((Ipv4Addr::LOCALHOST, 8081))
        );
    }

    #[test]
    fn health_address_accepts_ipv4_and_ipv6_loopback() {
        for address in ["127.0.0.1:0", "[::1]:8081"] {
            assert_eq!(
                parse_health_addr(Some(OsStr::new(address))).unwrap(),
                address.parse().unwrap()
            );
        }
    }

    #[test]
    fn health_address_rejects_invalid_and_non_loopback_values() {
        for address in ["", "localhost:8081", "127.0.0.1:65536"] {
            assert_eq!(
                parse_health_addr(Some(OsStr::new(address))),
                Err(ConfigError::InvalidHealthAddr)
            );
        }
        for address in ["0.0.0.0:8081", "[::]:8081", "192.0.2.1:8081"] {
            assert_eq!(
                parse_health_addr(Some(OsStr::new(address))),
                Err(ConfigError::NonLoopbackHealthAddr)
            );
        }
    }
}
