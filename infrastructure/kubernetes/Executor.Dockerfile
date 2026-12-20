FROM rust:1.100.1-slim-trixie AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY services/executor/Cargo.toml services/executor/build.rs services/executor/
COPY contracts/protobuf contracts/protobuf
COPY services/executor/src services/executor/src
RUN cargo build --locked --release -p prprdk-executor

FROM registry.k8s.io/kubectl:v1.37.0 AS cli
FROM debian:trixie-slim
COPY --from=build /src/target/release/prprdk-executor /usr/local/bin/
COPY --from=cli /bin/kubectl /usr/local/bin/
USER 10001:10001
ENTRYPOINT ["/usr/local/bin/prprdk-executor"]
