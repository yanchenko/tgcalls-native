# Consumer boundary: standalone library and optional process

The direct Rust API in this project is intended for a separately marked experimental integration and standalone clients. It is LGPL-3.0-only. Do not add it by default to ZeroClaw's Cargo graph, assume the ZeroClaw dependency allowlist accepts it, or distribute combined binaries without permission and a licensing review. A local explicitly opted-in experiment is distinct from a supported distribution. No ZeroClaw code is included here.

A normal ZeroClaw build remains native-free with respect to this integration: no tgcalls-native or tgcalls-native-sys dependency, no C++ compiler/WebRTC, no downloaded shared library. An experimental direct adapter explicitly enables its native feature in its own build and supplies the release-pinned dynamic shim. The caller owns TDLib signaling, account/peer authorization, actual call-key negotiation, Gemini broker, and exact call generation; this library sees only a verified call's key and signaling packets.

If process isolation becomes necessary, an optional separately compiled companion may host the same Rust API. The following is a proposed *future* versioned private IPC contract, not an implemented service:

- Parent starts subprocess with an inherited private duplex socket or two pipe descriptors, not a public listener. No credentials in args or environment. Version handshake binds exact protocol/build revision and negotiated PCM format.
- Exactly one active call generation. Frames carry explicit message type, generation, sequence and bounded payload length. Unknown versions, invalid lengths, out-of-order or stale commands fail closed.
- START accepts only a verified call's configured reference protocol and 256-byte key, direction and negotiated ICE server metadata. Raw account sessions, generic RPC, arbitrary files/URLs, and authentication requests do not cross the boundary.
- Bounded audio in/out: 480 samples of signed 16-bit little-endian mono at 48 kHz per frame, explicit backpressure, no allocation based on untrusted length. Bounded signaling packet (64 KiB) and bounded pending queue, state transitions, terminal exhaustion/refusal reported explicitly.
- STOP closes input/output admission for the exact generation. No later frames or signaling are delivered through that IPC generation; this is not a claim that an already-accepted upstream network frame can be retracted. Stop acknowledgement is after native completion. Caller uses a wall-clock watchdog spanning both command submission and completion; kill/reap unresponsive child and never reuse its generation.
- Owner-only authorization and consent revocation remain in the parent's dispatcher, not a raw incoming phone call event. No autonomous reconnect or automatic retries after an uncertain outcome. Logs omit credentials, PCM, signaling packets and personally identifying chat contents.
- Sidecar's LGPL notices, source, replacement/relinking and third-party dependency terms remain applicable. The separate process is a deployment/lifetime boundary, not a license loophole. Obtain maintainers' approval before any distribution.

The native wrapper owns an internal C++ callback queue; the downstream upstream engine has its own queues. There is no realtime SLA, no guarantee of wall deadline for direct STOP, and no proof of remote audio retraction. Direct native use must be supervised where a bounded teardown is required.

ABI2 capture freshness: use `Call::pop_pcm_fresh(Duration)` and
`CapturedPcm { frame, sequence, age }`. Sequence starts at 1 per Call,
increments with each accepted capture, does not reset at queue clear, and
gaps identify discarded/overrun frames. Stale frames are discarded under
the native queue mutex before returning the oldest remaining fresh frame.
None means no fresh frame, not silence. Age is measured from native
renderer callback entry to native pop, rounded upward; it excludes upstream
media latency and any subsequent elapsed handoff time. A consumer must add
its own elapsed handoff time and reset pairing/resampling on gaps. Limits
1µs–1s, e.g. 20ms. Legacy pop_pcm remains source-compatible, but ABI1
binaries are not ABI2 and must not be loaded; ABI4 rejects older shims. No upstream
PCM retraction is promised. The real
duplex gate must be rerun for the current ABI before claiming native verification.

ABI3-style transmit receipt (generation 1 only): `Call::push_pcm_tracked(&[i16; 480]) -> Result<u64, Error>`
returns a call-local submission sequence. `Call::tx_consumed_sequence()`
returns the last accepted sequence copied by the native Recorder callback,
or zero before any. No advance for a rejected Full, empty callback, or
discarded queue; terminal stop/failure rejects queries. The transport must
track the same call generation and playback epoch, place a response marker
on its final 10ms frame (after resampling/split/padding), and wait for that
exact sequence to be consumed. An overrun/revocation invalidates the marker;
do not retry or use another call's sequence. This proves the frame left the
local native FIFO in order, not that the remote party played or heard it.
ABI4 adds `tx_progress`, `push_pcm_tagged`, `purge_tx`. Progress and submission
receipts must match their nonzero TX generation; each generation starts with
zero consumed and its first accepted sequence is 1. Purge is a single native
queue-lock operation comparing the expected generation. It returns the new
generation, true old consumption and number discarded, without counting those
frames as consumed. Legacy scalar send/query are denied after purge. RX and
signaling sequence/state remain unchanged. An already copied Recorder frame
may still be delivered by the upstream engine; never claim remote hearing or
retraction. Unknown loss, expiry or failed purge still requires fail-closed
revocation; only an explicitly admitted interruption may transition to a new
TX generation. Retire old markers, split frames and pending receipts, and do
not authorize new physical sends before the matching purge succeeds. The ABI4
native synthetic peer test checks the pre-purge dual-tone/consumption gates and
an exact new-generation receipt from the real Recorder after purge.
