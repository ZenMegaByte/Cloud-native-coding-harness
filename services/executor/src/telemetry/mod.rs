use std::io;

use tracing::{Subscriber, level_filters::LevelFilter};

pub(crate) fn subscriber(max_level: LevelFilter) -> impl Subscriber {
    tracing_subscriber::fmt()
        .json()
        .with_max_level(max_level)
        .with_writer(io::stderr)
        .finish()
}

#[cfg(test)]
mod tests {
    use super::*;
    use tracing::{Level, enabled, subscriber::with_default};

    #[test]
    fn configured_level_filters_info_events() {
        with_default(subscriber(LevelFilter::WARN), || {
            assert!(!enabled!(Level::INFO));
            assert!(enabled!(Level::WARN));
        });
    }
}
