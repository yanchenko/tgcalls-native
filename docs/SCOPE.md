# First supported scope

- Official TelegramMessenger/tgcalls only; no NTgCalls, libtgvoip, TDLib credential management, signaling transport, chat history or AI provider integration.
- One-to-one audio, reference protocol version 11.0.0; caller supplies verified key and signaling. No video, groups, MTProto relay endpoints, proxy, call initiation, or protocol negotiation claims.
- Fixed 48kHz, 10ms signed 16-bit mono frame. Native source/sink copy samples into bounded queues; no Rust callbacks and no borrowed native buffers. Oldest rendered audio may be dropped under backpressure, transmit queue returns Full, signal overflow fails closed.
- Native handle is exclusively owned and thread-confined by safe Rust. Native worker callbacks hold shared C++ queue state, not the Rust handle.
- Native stop asynchronous; explicit stop has timeout, permanently closes admission. Drop waits for native completion; when bounded teardown matters run a supervised process. Native teardown exception quarantines instance until process exit rather than cross the C boundary.
- System library is a local dynamic shim, no hidden cargo network download or static LGPL dependency in a consumer. ABI checked at runtime. No crates.io publication until source, native link and synthetic duplex tests pass on supported targets.
