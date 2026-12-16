fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = "../../contracts/protobuf";
    let contract = "../../contracts/protobuf/prprdk_executor/v1/executor.proto";
    println!("cargo:rerun-if-changed={contract}");
    let mut config = prost_build::Config::new();
    config.protoc_executable(protoc_bin_vendored::protoc_bin_path()?);
    tonic_prost_build::configure()
        .build_client(false)
        .compile_with_config(config, &[contract], &[root])?;
    Ok(())
}
