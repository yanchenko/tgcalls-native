#![cfg(feature = "native")]
use tgcalls_native::{Call, Config, Error};

#[test]
#[ignore = "must use deliberate ABI1-version C fixture, never real native library"]
fn rejects_abi1_before_call_creation() {
    assert!(matches!(
        Call::new(Config {
            version: "11.0.0",
            key: &[17; 256],
            outgoing: true,
            enable_p2p: true,
            max_api_layer: 92,
            servers: &[],
        }),
        Err(Error::AbiMismatch)
    ));
}
