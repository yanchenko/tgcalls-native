#!/usr/bin/env bash
# Separate upstream host-test CLI and native wrapper trial. The source graph
# must already be materialized by prepare-harness.sh; no live calls allowed.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dir="$(cd "${1:?prepared harness required}" && pwd)"
mode="${2:?cli or shim}"
case "$mode" in
  cli) target=//submodules/TgVoipWebrtc/tgcalls/tools/cli:tgcalls_cli ;;
  shim) target=//local_tgcalls_native:libtgcalls_native_shim.so ;;
  *) exit 2 ;;
esac
expected="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tgcalls"]["commit"])' "$root/upstream-lock.json")"
test "$(git -C "$dir/submodules/TgVoipWebrtc/tgcalls" rev-parse HEAD)" = "$expected"
parent="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$root/harness-lock.json")"
test "$(git -C "$dir" rev-parse HEAD)" = "$parent"
if [[ "$mode" = shim ]]; then
  # The test-only macros are explicitly removed, not merely hidden behind API.
  python3 "$root/scripts/strip-test-macros.py" "$dir/submodules/TgVoipWebrtc/BUILD"
  mkdir -p "$dir/local_tgcalls_native"
  cp "$root/native/"{BUILD.bazel,tgcalls_native.cpp,exports.txt,exports.map} "$dir/local_tgcalls_native/"
  cp "$root/crates/tgcalls-native-sys/include/tgcalls_native.h" "$dir/local_tgcalls_native/"
  # A fresh link map is required for Linux license diagnostics.
  rm -f "$dir/local_tgcalls_native/native-shim.linkmap"
fi
case "$(uname -s)-$(uname -m)" in
  Linux-aarch64)
    export CC=clang-18 CXX=clang++-18 BAZEL_CXXOPTS=-std=c++17:-stdlib=libc++ BAZEL_LINKLIBS=-lc++:-lc++abi:-lm
    ;;
  Darwin-arm64) xcodebuild -version | grep -Fx 'Xcode 27.1' ;;
  *) echo "unsupported host" >&2; exit 1 ;;
esac
cd "$dir"
args=(build "$target" --jobs="${TGCALLS_BUILD_JOBS:-2}" --strategy=Genrule=standalone --spawn_strategy=standalone)
if [[ "$mode" = shim ]]; then args+=(--force_pic); fi
./build-input/bazel-pinned "${args[@]}"

if [[ "$mode" = shim ]]; then
  # Verify resolved compile action flags, not merely the text patch.
  ./build-input/bazel-pinned aquery "mnemonic(\"CppCompile\",deps($target))" \
    --include_commandline --output=text --force_pic > "$dir/native-shim-aquery.txt"
  # Same toolchain environment and PIC configuration as the verified build.
  ./build-input/bazel-pinned aquery "mnemonic(\"CppLink\",deps($target))" \
    --output=jsonproto --force_pic > "$dir/native-link-graph.json"
  if grep -Eq -- '-DTGCALLS_ALLOW_(EXTERNAL_WASM_CORE|TEST_KNOBS)(=| |$)' "$dir/native-shim-aquery.txt"; then
    echo "refuse candidate with upstream test flags still present" >&2
    exit 1
  fi
fi
