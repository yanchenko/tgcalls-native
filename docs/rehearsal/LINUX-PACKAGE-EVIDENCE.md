# Exact Linux packaging evidence and distribution review

[Run 52541741967, job 162561066632](https://github.com/yanchenko/tgcalls-native/actions/runs/52541741967/job/162561066632)
on remote commit 1521a078ee0db7965b554d30eed404138fe13233, build and
native gate all green (2026-12-29). No binary artifact was uploaded.

- Official CLI 101,608,320 bytes. Both endpoints established at 0.032s;
  audible frames 980/980.
- Rust official reference two-way audio passed 1/1, 0.43s.
- Native library 81,367,280 bytes; SHA256
  108b9d94d7690e6ecd57a9b9ababc5074bac64131e954646b681d0f73f2a110c.
- Internal deterministic tar.gz 19,167,884 bytes; SHA256
  d6774a7df9457870e3565144edf6ef0c4f93b7260659a3d4de7fe6cef60b5dd5.
- Fresh source-only directory and fresh Cargo target unpacked archive,
  validated files, linked against the same .so and repeated the actual
  native audio test 1/1 pass, 0.43s. Same CI host only.
- AArch64, ABI1; ELF NEEDED ld-linux-aarch64.so.1, libbz2.so.1.0,
  libc++.so.1, libc++abi.so.1, libc.so.6, libm.so.6, libunwind.so.1,
  libz.so.1. Highest observed glibc version reference 2.38, not a
  certified distribution floor.

## Actual resolved CppLink input inventory

Job logs step "Record exact link graph for independent distribution review"
contains 1,967 unique paths. This is candidate input inventory, not a
linker map of archive members selected or a full SBOM.

| input path group | count |
|---|---:|
| WebRTC total | 1310 |
| BoringSSL | 397 |
| OpenH264 | 80 |
| tgcalls | 69 |
| WAMR | 45 |
| libyuv | 42 |
| RNNoise | 7 |
| FFmpeg | 4 |
| dav1d | 1 |
| libvpx | 1 |
| Opus | 1 |
| SVT-AV1 | 1 |
| shim, export maps, rules_cc / local compiler | 9 |
| total | 1967 |

WebRTC subgroups: WebRTC 1154, absl 129, libsrtp 17, Cisco SFrame 5,
crc32c 2, pffft 2, WebRTC RNNoise 1. Static archives in the resolved path
inventory: libavcodec.a, libavformat.a, libavutil.a, libswresample.a,
libdav1d.a, libVPX.a, libopus.a, libSvtAv1Enc.a.

Exact pins: tgcalls 4f025c69cf3001c7bfac995264b9bba29c26612c; actual
harness WebRTC f52456fd658c01de0551d23a44ebfffe0f35c128 (not Desktop
tg_owt); dav1d 330e20672e85f9de1678dccd6957845898ef57a1;
libvpx 83cecfe89e44e098c894674009aae53742143978. All other vendored
files derive from Telegram-iOS parent 4ebd2faeb33c45802e64a49be1de3fe968aa9f1b.
Opus 1.6.1 source tar blob 1fd46dc05644691888dc66aed8e470e9279517df;
SVT-AV1 v4.2.0 vendor comment pins 9292ec8e32bce26f781f277ec8739b53426c4300.
SFrame vendor comment pins 6a37f061f4eda0c6594c91ecf99b5ff498c8c124.
These source identities need to be checked in the corresponding-source
preparation; comments do not establish complete source equivalence.

## License evidence so far

This is a preliminary technical review, not a distribution approval or legal
opinion. Exact license blobs:

- Official [tgcalls LGPLv3](https://github.com/TelegramMessenger/tgcalls/blob/4f025c69cf3001c7bfac995264b9bba29c26612c/LICENSE)
  65c5ca88a67c30becee01c5a8816d964b03862f9.
- [WebRTC LICENSE](https://github.com/ali-fareed/webrtc/blob/f52456fd658c01de0551d23a44ebfffe0f35c128/LICENSE)
  4c41b7b251e2f7606c70fad48eb92c8a2bc8e357 and
  [PATENTS](https://github.com/ali-fareed/webrtc/blob/f52456fd658c01de0551d23a44ebfffe0f35c128/PATENTS)
  190607ac2619bcb28f5c3af61a2fda3953364f7c.
- Parent vendored BoringSSL LICENSE fc1cebbad7882c2f1d6d705a1a314ae175b34912
  (OpenSSL and ISC); WAMR LICENSE c6bd7e0c590f2f5be25d1e88402601c159c5ef68
  (Apache2.0); libyuv LICENSE c911747a6b53f063503992c3903d932f54cf6c57
  and PATENTS 64aa5c90d8fd97484876870a6722163468e9c0e7.
- SVT-AV1 LICENSE.md aff96d15ed2018f3867a87ff8f1120c2ab93fe41,
  LICENSE-BSD2.md 4d380cfb5c8b1406cdfbe0388b81d642304ab766,
  PATENTS.md 1de4dd7531b907d3b597161172fb27ef70a998ad.
- [FFmpeg vendored LICENSE](https://github.com/TelegramMessenger/Telegram-iOS/blob/4ebd2faeb33c45802e64a49be1de3fe968aa9f1b/submodules/ffmpeg/Sources/FFMpeg/ffmpeg-8.1.2/LICENSE.md)
  371b0913ce7c199c4092d9344680c80f78ebeb2a describes LGPL2.1+ primary,
  with optional GPL/nonfree components. [Build script](https://github.com/TelegramMessenger/Telegram-iOS/blob/4ebd2faeb33c45802e64a49be1de3fe968aa9f1b/submodules/ffmpeg/Sources/FFMpeg/build-ffmpeg-bazel.sh)
  5015e7489a79430dfa91fbeca5b81bec9c3c9350 and BUILD set 8.1.2 and do not
  explicitly enable GPL/nonfree; actual generated config not yet captured.
  All FFmpeg COPYing texts present in vendor source. Verify built configuration,
  not just the visible flags.

OpenH264 and RNNoise directory-level notices not found at expected vendor
paths; examine exact vendored source headers and matching upstream revision
rather than substituting latest license. Full transitive third-party notice
closure in WebRTC and BoringSSL, static FFmpeg, codecs, WASM runtime and
toolchain remains open. Review copyright text/patents, not just SPDX labels.

## Next narrow review gate before binary upload

Use an actual link map from the same verified build and include archive
members consumed, full linker arguments and input/config provenance
without leaking environment/credentials. Capture actual generated FFmpeg
configuration/licensing, full source tree hashes incl. Gitlink sources,
Bazel external module lock/patches/version/digests and notices from the
actual graph. Scope source material to used dependencies and all material
needed to regenerate the exact linked library, not unrelated mobile app
accounts or secrets. Deliver corresponding source under applicable licenses
with build/link/replacement instructions and matching immutable source
archive digest, verify appropriate access and all relevant licenses.
Obtain independent distribution/license review before a user-downloadable
binary artifact or crate publication; do not conflate internal package
test with approval. No native rerun is initiated by this document.

### Next candidate collector (not executed yet)

The diagnostic Linux build adds GNU linker map output on the unique shim
target, discards any stale map before the build, and refuses license
evidence without the map and actual FFmpeg config macros. The collector
creates internal archives directly from verified Git commits for selected
parent build/vendor paths, all used harness submodules and our wrapper;
it adds the macro-strip patch, generated config repo files, resolved
Bazel lock and actual FFmpeg config files. It indexes notice paths and Git
blob IDs, including notice files inside the exact vendored Opus tarball.
Untracked files and working-copy credential files are not included by
Git archive. Tests exercise this boundary on a synthetic repo.

The archival selection and license filename index are conservative
candidate evidence, **not** final completeness: reviewers must reconcile
the link map archive members and the resolved external dependency graph
with included source and all required notices (including headers), verify
actual build and replacement/relink instructions, and determine if any
needed root build materials or patches were missed. The CI log reports
archive hashes/size, resolved archive-member paths and config macros only.
The source archives and raw maps are runner-local; no upload is enabled
in this candidate, including source. An independently reviewed later
source-only delivery mechanism and distribution approval are necessary
before a downloadable native binary can be produced. No release.

### Diagnostic run 52550955741: native green, evidence collection failed

Run [52550955741](https://github.com/yanchenko/tgcalls-native/actions/runs/52550955741)
job 162592860531 on 680edfd8 passed CLI (982/981 audible frames),
native build/exports/test, and fresh unpacked consumer test. The library
was 81,367,280 bytes and the internal archive 19,167,883 bytes (SHA256
63e68472cd2cac08ee59c8ba09a511d1c13910d86d08f097d47e70631e580689).
Final evidence collector failed at the assertion for config.h; no final
source manifest or FFmpeg/license data persisted. Link map existence and
source archive commands had already passed, but map contents and license
closure remain unverified.

Exact pinned build script blob 5015e7489a79430dfa91fbeca5b81bec9c3c9350,
lines 123–124: config runs in `$SCRATCH/$RAW_ARCH`;
line 175: marker lives in `$THIN/$RAW_ARCH`, the install prefix.
Correct collector selects `build/scratch/linux_arm64` actual config files
and `build/thin/linux_arm64/configured_marker` separately. Fixture tests
the distinction and fails closed if actual config is absent. This is a
source-only test correction, not new CI or license approval.
