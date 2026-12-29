#!/usr/bin/env bash
# This checks the Rust/C ABI contract only. It NEVER tests official tgcalls.
set -euo pipefail
cd "$(dirname "$0")/.."
dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT
case "$(uname -s)" in
  Linux) cc -Icrates/tgcalls-native-sys/include -std=c11 -Wall -Wextra -Werror -fPIC -shared native/tests/abi_fixture.c -o "$dir/libtgcalls_native_shim.so"
    export LD_LIBRARY_PATH="$dir" ;;
  Darwin) cc -Icrates/tgcalls-native-sys/include -std=c11 -Wall -Wextra -Werror -fPIC -dynamiclib native/tests/abi_fixture.c -o "$dir/libtgcalls_native_shim.dylib"
    export DYLD_LIBRARY_PATH="$dir" ;;
  *) echo "unsupported fixture target" >&2; exit 1 ;;
esac
export TGCALLS_NATIVE_LIB_DIR="$dir"
cargo test --locked --offline --features native --test abi_fixture -- --ignored
cargo test --locked --offline --features native --doc

# Wrong ABI version fixture deliberately still exports all symbols; proves
# the runtime guard rejects it before creation, independently of link failure.
mkdir "$dir/abi1"
case "$(uname -s)" in
  Linux) cc -DTGN_TEST_ABI_VERSION=1 -Icrates/tgcalls-native-sys/include -std=c11 -Wall -Wextra -Werror -fPIC -shared native/tests/abi_fixture.c -o "$dir/abi1/libtgcalls_native_shim.so"
    export LD_LIBRARY_PATH="$dir/abi1" ;;
  Darwin) cc -DTGN_TEST_ABI_VERSION=1 -Icrates/tgcalls-native-sys/include -std=c11 -Wall -Wextra -Werror -fPIC -dynamiclib native/tests/abi_fixture.c -o "$dir/abi1/libtgcalls_native_shim.dylib"
    export DYLD_LIBRARY_PATH="$dir/abi1" ;;
esac
export TGCALLS_NATIVE_LIB_DIR="$dir/abi1"
cargo test --locked --offline --features native --test abi_version_mismatch -- --ignored
