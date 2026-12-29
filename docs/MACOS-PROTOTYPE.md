# Mac ARM64 prototype loader gate (not yet run)

Linux ARM64 official CLI, native audio and clean unpacked consumer passed
on the pinned source tree (run 52541741967). Mac native jobs previously
cancelled without obtaining a hosted runner. No Mac native link/load
result exists yet. This branch does not retry or schedule those jobs.
It is an independent functionality-only trial, manual dispatch only (if
specifically authorized), no source or binary artifact upload, no release.

The pinned upstream host BUILD selects macOS platform helpers and
CoreFoundation/Security for tgcalls_core host CLI. Our wrapper likewise
selects Mach-O shared library install name
`@rpath/libtgcalls_native_shim.dylib` and exact C exports.
Use the ordinary [xcode-27 ARM64 runner image](https://github.com/actions/runner-images/blob/main/images/macos/xcode-27-arm64-Readme.md)
and exact Xcode 27.1 developer directory. Pinned Bazel and its actual
harness graph are unchanged. The image lists CMake/Ninja/pkgconf but
not Meson, required by the pinned dav1d build script; the workflow
creates a temporary Python3.12 virtual environment and installs pinned
Meson 1.9.1 through normal package management. No paid or larger runner.

## Evidence stages

1. Build official CLI and native shim under matching source/toolchain.
   CLI is **not executed**; there is no macOS egress-denied synthetic
   transport fixture yet.
2. Verify ARM64 Mach-O, exact install name, 10 exported symbols, and
   print actual dependent libraries, min OS/build metadata, size and
   checksum using lipo/otool/vtool/nm. No unsupported compatibility claims;
   compare actual min OS to the intended user host.
3. Fresh source-only directory, fresh Cargo target and exact copied
   local dylib. Build a Rust loader test using the dylib; execute only
   three non-network ABI/version queries (no Call object, credentials,
   sockets or media). Execute only under fail-closed macOS network-denied
   sandbox-exec after a local socket bind-refusal sentinel; wall watchdog
   bounds the loader. This is IP/network confinement, not a filesystem sandbox. Build/link the synthetic duplex test but **do not
   run** it. This checks loader path and ABI, not real Mac calls. On Linux
   the new loader test passes against the existing compiled C ABI fixture,
   meaning test wiring is verified, not the actual Mac library.
4. Later develop a separately reviewed Mac egress-denied synthetic
   transport fixture or use an authorized, isolated test environment.
   Linux dummy-interface approach is not portable and a loopback alias
   alone would still be ignored by WebRTC. Do not alter user machine
   network, control host firewall, or contact live peers just to test.

For a user-local prototype (only once explicitly authorized to build
on that Mac), use the same pinned source checkout/harness scripts and
exact Xcode/tools; do not download a mismatched library or claim
CI-internal bytes are available. Run `scripts/verify-macos-consumer.sh
/absolute/path/libtgcalls_native_shim.dylib` against the locally built
dylib. The ZeroClaw experimental adapter remains opt-in and must supply
verified peer, call key, signaling and stop lifecycle outside this shim.
No public artifact distribution or crate publication in this trial.
