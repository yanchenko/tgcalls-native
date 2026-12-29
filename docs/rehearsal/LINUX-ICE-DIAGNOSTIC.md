# Isolated Linux ICE fixture correction

CI run 52527084190 on diagnostic commit ccb21b02 successfully compiled
the official CLI (2,083 actions, 1,543s, 101,608,320 bytes), exchanged
synthetic signaling, then both endpoints stayed Reconnecting and reported
zero audible frames. No native Rust shim gate ran.

Exact pinned WebRTC f52456fd658c01de0551d23a44ebfffe0f35c128:
- [rtc_base/network.h](https://github.com/ali-fareed/webrtc/blob/f52456fd658c01de0551d23a44ebfffe0f35c128/rtc_base/network.h#L58):
  default mask explicitly ignores loopback.
- [api/peer_connection_interface.h](https://github.com/ali-fareed/webrtc/blob/f52456fd658c01de0551d23a44ebfffe0f35c128/api/peer_connection_interface.h#L1605):
  factory Options default to this mask.
- [pc/peer_connection_factory.cc](https://github.com/ali-fareed/webrtc/blob/f52456fd658c01de0551d23a44ebfffe0f35c128/pc/peer_connection_factory.cc#L327):
  applies mask to allocator.
- [engine](https://github.com/TelegramMessenger/tgcalls/blob/4f025c69cf3001c7bfac995264b9bba29c26612c/tgcalls/v2/InstanceV2ReferenceImpl.cpp)
  constructs BasicNetworkManager and BasicPortAllocator for version 11.0.0.
  [CLI](https://github.com/TelegramMessenger/tgcalls/blob/4f025c69cf3001c7bfac995264b9bba29c26612c/tools/cli/main.cpp)
  enables P2P and explicitly uses an empty list of RTC servers in p2p mode.

Our namespace previously exposed only lo. There could be no eligible
non-loopback host interface for ordinary ICE gathering. This is direct
source evidence of a fixture defect, not yet proof of the entire diagnosis.

The correction creates a peerless dummy eth0 with a test-only RFC5737
address 192.0.2.1/32 solely **after** unshare has entered its fresh network
namespace and verified lo is the only initial link. It checks interface
inventory, dummy type, absence of default IPv4/v6 routes and absence of
routes to documentation-only destinations. The process still runs with
all capabilities dropped, no-new-privs, sanitized environment and timeout.
No host adapter is connected or modified. This remains IP network
isolation rather than a filesystem or Unix socket sandbox.

Fast preflight: two local UDP sockets bind 192.0.2.1 and exchange synthetic
bytes inside that namespace; it runs before costly Bazel compilation. A
cloud local unshare attempt was blocked by netlink permissions, so actual
preflight remains for standard Linux CI. The official CLI and Rust
opposite-tone PCM gates are unchanged; CLI failures now expose a bounded
tail of synthetic RTC logging as well as their real exit status. No
production network setting, tgcalls code, Rust ABI or pins changed.

Do not call this fixed until full CI proves correct two-way PCM and native
stop/lifecycle. No external network, Telegram account, real user media,
macOS runner or release is authorized by this diagnostic.
