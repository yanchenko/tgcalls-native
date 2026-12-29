#![cfg(feature = "native")]

use tgcalls_native_sys as sys;

/// Loader/ABI-only test: no native Call, signaling, credentials, or PCM.
/// In a native run this checks the real linked library, not the C fixture.
#[test]
fn exact_abi_and_reference_version_without_creating_a_call() {
    // SAFETY: no arguments, the version query only reads bounded C strings.
    // Neither native function creates a Call or starts an audio session.
    unsafe {
        assert_eq!(sys::tgn_abi_version(), sys::ABI_VERSION);
        assert_eq!(sys::tgn_supported_version(c"11.0.0".as_ptr()), sys::OK);
        assert_eq!(
            sys::tgn_supported_version(c"unsupported".as_ptr()),
            sys::INVALID
        );
    }
}
