# tgcalls-native (development preview)

A narrow, standalone Rust interface to the **official** [Telegram Calls Library](https://github.com/TelegramMessenger/tgcalls), not the similarly named NTgCalls ecosystem. No Telegram account, MTProto client or AI backend is included. This project is not endorsed by Telegram.

**Status:** pre-release. The source-only ABI and reference-engine audio wrapper are under development; native linking, independent two-way PCM tests and platform builds are release gates. No crates.io release has been published.

The first scope is private one-to-one audio using the official reference engine protocol 11.0.0. It accepts a caller's already-negotiated key and signaling packets and exchanges 10-ms, 48 kHz mono PCM frames. No native device is opened by our wrapper. The Rust handle is thread-confined; native media callbacks live entirely in C++ and copy into bounded queues. See [scope and limitations](docs/SCOPE.md).

## Source and build

The library revision follows an official Telegram **client release**, never the latest arbitrary tgcalls commit. [PROVENANCE.md](docs/PROVENANCE.md) records the released client, submodule revision and matching official build dependencies. The checked-in C header and hand-reviewed Rust declarations are the only exported binding surface.

The default build never downloads or links native libraries:

```sh
cargo test --workspace --locked
# Explicit C ABI fixture (NOT the native Telegram engine):
scripts/test-abi-fixture.sh
```

Once the native shim has been built and validated with the recorded upstream dependency graph:

```sh
export TGCALLS_NATIVE_LIB_DIR=/absolute/path/to/shim-libraries
# Library loader path must reference the same validated library.
export LD_LIBRARY_PATH="$TGCALLS_NATIVE_LIB_DIR"
cargo test --features native --locked
# The hosted Linux candidate workflow runs the actual two-way audio test
# under a no-egress network namespace and external watchdog.
# Do not run live/account tests; see docs/RELEASE-GATES.md.
```

On macOS use `DYLD_LIBRARY_PATH` instead. Linux ARM64 and x86-64 are separate candidate build paths, not a support or release claim. The x86-64 path applies the source-locked harness compatibility patch and retains Linux's SSE2 runtime fallback; optimized AVX2/FMA objects are linked but dispatch remains disabled. Validate the resulting artifact and dynamic dependencies on the actual target before use. The native feature is deliberately opt-in. It requires a local dynamic shim; Cargo does not download a binary or execute an external package manager. Do not use an untrusted shared library.

An actual usage integration must handle Telegram's authorization, call signaling, verified peer and key agreement separately. Never pass live credentials to the synthetic duplex test. The initial safe API intentionally does not expose all upstream engines or group/video APIs.

## Licensing and distribution

The wrapper and shim are LGPL-3.0-only. The upstream tgcalls source is LGPL v3, and its WebRTC/codec dependencies have separate terms. See [LICENSE](LICENSE), [GPL v3](COPYING.GPL-3), and [licensing policy](docs/LICENSING.md). This project does not add a dependency to ZeroClaw or publish native binaries by default. No release until correspondence, required notices and replacement/relinking rights are verified.

## ABI4 generation-bound TX purge (prototype)

The fresh-capture and tracked-transmit APIs are additive at Rust source level,
but ABI4 requires a newly built matching native library (16 exported C
symbols); ABI1–3 binaries are not compatible and must not be used. Existing `pop_pcm()`
retains FIFO behavior; realtime consumers should use
`pop_pcm_fresh(max_age)` with the returned native monotonic age and
sequence. Empty/all stale means `None`; gaps indicate loss. Count elapsed
handoff time conservatively from before the FFI call and reset paired
frames/resampler on discontinuity. The upstream media/decoder delay is
not included. See [integration](docs/ZEROCLAW-INTEGRATION.md).

The ABI3-style `push_pcm_tracked(&frame)`, `tx_consumed_sequence()` and
`push_pcm` are valid in initial TX generation 1 only. Successful submissions
get a strictly increasing sequence starting at 1. Consumption advances only when the native Recorder copies
that frame out of the local FIFO. Full rejects the offered frame without a
sequence. A caller must revoke the exact call on overflow/loss rather than
retry an old frame. Failure and stop invalidate receipt reads. This is not
an encoding, network delivery, remote speaker or hearing acknowledgement;
it is a local queue-consumption boundary. Actual native/consumer validation
must pass on this ABI before use. No release or binary distribution.

`tx_progress()` returns the current generation and actual copied sequence;
`push_pcm_tagged(generation, &frame)` returns a nonzero sequence bound to that
generation. An explicit `purge_tx(generation)` atomically zeroes and discards
queued TX audio, returns the new generation plus old consumed/discarded counts,
and starts the new sequence at zero. Stale generations fail definitively;
scalar ABI3-style TX APIs refuse after a purge. Purge does not acknowledge old
frames, affect RX/signaling or retract already-copied upstream audio. Use it
only for a verified intentional interruption, never to repair unknown loss.
