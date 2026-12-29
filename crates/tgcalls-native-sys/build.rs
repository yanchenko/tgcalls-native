use std::{env, path::PathBuf};

fn main() {
    println!("cargo:rerun-if-env-changed=TGCALLS_NATIVE_LIB_DIR");
    if env::var_os("CARGO_FEATURE_NATIVE").is_none() {
        return;
    }
    let dir = PathBuf::from(env::var_os("TGCALLS_NATIVE_LIB_DIR").expect(
        "native feature requires a locally built official shim: set TGCALLS_NATIVE_LIB_DIR",
    ));
    let dir = dir.canonicalize().expect("shim directory must exist");
    assert!(dir.is_dir(), "shim path must be a directory");
    let suffix = match env::var("CARGO_CFG_TARGET_OS").as_deref() {
        Ok("linux") => "so",
        Ok("macos") => "dylib",
        _ => panic!("native feature currently supports Linux and macOS only"),
    };
    assert!(
        dir.join(format!("libtgcalls_native_shim.{suffix}"))
            .is_file(),
        "missing native shim"
    );
    println!("cargo:rustc-link-search=native={}", dir.display());
    println!("cargo:rustc-link-lib=dylib=tgcalls_native_shim");
}
