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

host="$(uname -s)-$(uname -m)"
if [[ "$host" = Linux-x86_64 ]]; then
  # Prove the exact staged upstream patch is the graph being built. Bazel may
  # refresh its generated MODULE lockfile during the preceding CLI build;
  # the other tracked source files (apart from the pinned submodule overlay)
  # must still match the staged graph.
  git -C "$dir" diff --cached --full-index --binary --no-renames --no-ext-diff HEAD \
    | cmp - "$root/native/linux-x86-harness.patch"
  git -C "$dir" diff --exit-code --ignore-submodules=all -- . ':!MODULE.bazel.lock'
fi
if [[ "$mode" = shim ]]; then
  # The test-only macros are explicitly removed, not merely hidden behind API.
  python3 "$root/scripts/strip-test-macros.py" "$dir/submodules/TgVoipWebrtc/BUILD"
  mkdir -p "$dir/local_tgcalls_native"
  cp "$root/native/"{BUILD.bazel,tgcalls_native.cpp,capture_queue.h,tx_queue.h,audio_cadence.h,exports.txt,exports.map} "$dir/local_tgcalls_native/"
  cp "$root/crates/tgcalls-native-sys/include/tgcalls_native.h" "$dir/local_tgcalls_native/"
fi
case "$host" in
  Linux-aarch64|Linux-x86_64)
    export CC=clang-18 CXX=clang++-18 BAZEL_CXXOPTS=-std=c++17:-stdlib=libc++ BAZEL_LINKLIBS=-lc++:-lc++abi:-lm
    ;;
  Darwin-arm64) xcodebuild -version | grep -Fx 'Xcode 27.1' ;;
  *) echo "unsupported host" >&2; exit 1 ;;
esac
cd "$dir"
args=(build "$target" --jobs="${TGCALLS_BUILD_JOBS:-2}" --strategy=Genrule=standalone --spawn_strategy=standalone)
if [[ "$mode" = shim ]]; then args+=(--force_pic); fi

if [[ "$host" = Linux-x86_64 ]]; then
  # Only the optimized translation units need these ISA flags; the rest
  # of WebRTC, including CPU dispatch, remains on the x86-64 baseline.
  # Linux's existing WEBRTC_ENABLE_AVX2 omission leaves runtime dispatch
  # on the SSE2 fallback; we still link the referenced AVX2 routines.
  arch_args=(
    '--per_file_copt=^third-party/webrtc/webrtc/.*_avx2\.cc$@-mavx2,-mfma'
    '--per_file_copt=^third-party/webrtc/crc32c/third_party/crc32c/src/crc32c_sse42\.cc$@-msse4.2'
  )
  args+=("${arch_args[@]}")
fi
./build-input/bazel-pinned "${args[@]}"

if [[ "$mode" = shim ]]; then
  # Verify resolved compile action flags, not merely the text patch.
  if [[ "$host" = Linux-x86_64 ]]; then
    ./build-input/bazel-pinned aquery "mnemonic(\"CppCompile\",deps($target))" \
      --include_commandline --include_param_files --noinclude_artifacts --output=jsonproto \
      --force_pic "${arch_args[@]}" > "$dir/native-shim-aquery.json"
    python3 "$root/scripts/check-x86-compile-actions.py" "$dir/native-shim-aquery.json"
  else
    ./build-input/bazel-pinned aquery "mnemonic(\"CppCompile\",deps($target))" \
      --include_commandline --output=text --force_pic > "$dir/native-shim-aquery.txt"
    if grep -Eq -- '-DTGCALLS_ALLOW_(EXTERNAL_WASM_CORE|TEST_KNOBS)(=| |$)' "$dir/native-shim-aquery.txt"; then
      echo "refuse candidate with upstream test flags still present" >&2
      exit 1
    fi
  fi
fi
