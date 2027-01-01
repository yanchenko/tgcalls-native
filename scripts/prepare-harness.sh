#!/usr/bin/env bash
# Materialize the explicitly pinned candidate source graph in a NEW directory.
# No Telegram credentials, external cloud accounts or arbitrary branch HEAD.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) platform=linux-x86_64; assert_sha=sha256sum ;;
  Linux-aarch64) platform=linux-arm64; assert_sha=sha256sum ;;
  Darwin-arm64) platform=darwin-arm64; assert_sha=shasum ;;
  *) echo "unsupported host graph; only Linux ARM64/x86-64 and macOS ARM64 candidates" >&2; exit 1 ;;
esac
dir="${1:?empty new harness directory required}"
test ! -e "$dir" || { echo "refuse to overwrite existing harness" >&2; exit 1; }
mkdir -p "$dir"
dir="$(cd "$dir" && pwd)"
lock="$root/harness-lock.json"
read_lock() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$lock" "$1"; }
parent="$(read_lock commit)"
original="$(read_lock original_tgcalls)"
webrtc="$(read_lock webrtc)"
engine="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tgcalls"]["commit"])' "$root/upstream-lock.json")"
git -C "$dir" init -q
git -C "$dir" remote add origin "$(read_lock repository)"
git -C "$dir" fetch --depth=1 --no-tags origin "$parent"
git -C "$dir" checkout --detach FETCH_HEAD
test "$(git -C "$dir" rev-parse HEAD)" = "$parent"
test "$(git -C "$dir" rev-parse HEAD:submodules/TgVoipWebrtc/BUILD)" = "$(read_lock build_blob)"
test "$(git -C "$dir" rev-parse HEAD:MODULE.bazel)" = "$(read_lock module_blob)"
test "$(git -C "$dir" rev-parse HEAD:submodules/TgVoipWebrtc/tgcalls)" = "$original"
test "$(git -C "$dir" rev-parse HEAD:third-party/webrtc/webrtc)" = "$webrtc"
# Only submodules used by this build graph; never clone mobile app credential/config repositories.
git -C "$dir" submodule update --init --recursive --depth=1 -- \
  build-system/bazel-rules/rules_apple build-system/bazel-rules/rules_swift \
  build-system/bazel-rules/apple_support build-system/bazel-rules/rules_xcodeproj \
  third-party/libvpx/libvpx third-party/webrtc/webrtc third-party/dav1d/dav1d \
  submodules/TgVoipWebrtc/tgcalls
test "$(git -C "$dir/third-party/webrtc/webrtc" rev-parse HEAD)" = "$webrtc"
test "$(git -C "$dir/submodules/TgVoipWebrtc/tgcalls" rev-parse HEAD)" = "$original"
git -C "$dir/submodules/TgVoipWebrtc/tgcalls" fetch --depth=1 --no-tags https://github.com/TelegramMessenger/tgcalls.git "$engine"
git -C "$dir/submodules/TgVoipWebrtc/tgcalls" checkout --detach FETCH_HEAD
test "$(git -C "$dir/submodules/TgVoipWebrtc/tgcalls" rev-parse HEAD)" = "$engine"

if [[ "$platform" = linux-x86_64 ]]; then
  # Patch exact graph files at the pinned parent; no fuzzy or 3-way fallback.
  git -C "$dir" apply --check --index "$root/native/linux-x86-harness.patch"
  git -C "$dir" apply --index "$root/native/linux-x86-harness.patch"
fi
mkdir -p "$dir/build-input/configuration-repository"
printf 'module(\n    name = "build_configuration",\n)\n' > "$dir/build-input/configuration-repository/MODULE.bazel"
touch "$dir/build-input/configuration-repository/BUILD" "$dir/build-input/configuration-repository/WORKSPACE"

sha="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bazel"][sys.argv[2]+"-sha256"])' "$lock" "$platform")"
bazel_version="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bazel"]["version"])' "$lock")"
bazel="$dir/build-input/bazel-pinned"
curl --fail --location --retry 2 --proto '=https' --max-time 300 \
  "https://github.com/bazelbuild/bazel/releases/download/$bazel_version/bazel-$bazel_version-$platform" -o "$bazel"
if [[ "$assert_sha" = sha256sum ]]; then
  printf '%s  %s\n' "$sha" "$bazel" | sha256sum -c -
else
  printf '%s  %s\n' "$sha" "$bazel" | shasum -a 256 -c -
fi
chmod +x "$bazel"
printf 'Prepared candidate graph %s + released tgcalls %s\n' "$parent" "$engine"
