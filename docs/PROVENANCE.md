# Upstream provenance

Production API source is pinned to Telegram Desktop's released **v7.5.4** (2026-12-22), commit `be80088b699f1e9e3f1a1c1f9cc7302d97978441`, not an unreleased tgcalls HEAD.

- Desktop gitlink path: `Telegram/ThirdParty/tgcalls`; verified official URL from the tag's `.gitmodules`.
- Official TelegramMessenger/tgcalls gitlink: `4f025c69cf3001c7bfac995264b9bba29c26612c`.
- Desktop WebRTC M159 fork: `desktop-app/tg_owt b0f60203a4348eb4062346a18276170a499f9234`; same revision in release tag's prepare.py, centos Dockerfile, Snap and macOS workflow.
- Native private audio interfaces checked against this tgcalls revision: `Instance.h`, `FakeAudioDeviceModule.h`, `AudioFrame.h`, `v2/InstanceV2ReferenceImpl.h`.
- The official no-account test CLI is present in this same tgcalls revision under `tools/cli`. Its Bazel graph belongs to Telegram-iOS; that build graph and its WebRTC revision must be pinned separately. Do not imply that the Telegram-iOS dependencies equal Desktop's tg_owt revision.

Primary evidence: [release](https://github.com/telegramdesktop/tdesktop/releases/tag/v7.5.4), [gitlink change](https://github.com/telegramdesktop/tdesktop/commit/a545a54c6e9b9ea6c3bfb8546eeae2aba7eccceb), [unchanged through release](https://github.com/telegramdesktop/tdesktop/compare/a545a54c6e9b9ea6c3bfb8546eeae2aba7eccceb...v7.5.4), [matching WebRTC pin](https://github.com/telegramdesktop/tdesktop/blob/v7.5.4/Telegram/build/prepare/prepare.py), [engine](https://github.com/TelegramMessenger/tgcalls/tree/4f025c69cf3001c7bfac995264b9bba29c26612c), [synthetic P2P CLI](https://github.com/TelegramMessenger/tgcalls/blob/4f025c69cf3001c7bfac995264b9bba29c26612c/tools/cli/main.cpp).

The release-discovery job may propose a new lock based on a later official stable Desktop release. It cannot change the lock on its own, build an arbitrary branch head, or publish a crate.

## Synthetic headless build candidate

Separately pinned official Telegram-iOS source graph `4ebd2faeb33c45802e64a49be1de3fe968aa9f1b` (app 13.3.1) has its original tgcalls gitlink `9437d612ae67620d25ae5cbd96c91ed0f831ed5a`, WebRTC M159 `f52456fd658c01de0551d23a44ebfffe0f35c128`. The released Desktop tgcalls `4f025c69...` is 37 commits ahead with no divergence and only a newly added header covered by the existing header glob. The experiment overlays **only** that released engine and validates the immutable graph identifiers and native ABI. This is a candidate, not yet a demonstrated compatible build; it does not claim matching Desktop's distinct tg_owt source graph.

See [exact harness](https://github.com/TelegramMessenger/Telegram-iOS/commit/4ebd2faeb33c45802e64a49be1de3fe968aa9f1b), [WebRTC gitlink](https://github.com/TelegramMessenger/Telegram-iOS/commit/ae40e9fab29cd323d5e5b0164e9b84cdfa770612), [Bazel graph](https://github.com/TelegramMessenger/Telegram-iOS/blob/4ebd2faeb33c45802e64a49be1de3fe968aa9f1b/submodules/TgVoipWebrtc/BUILD). `harness-lock.json` marks compatibility unbuilt until tested. The native trial follows official Linux ARM64 and macOS ARM64 build configuration; Linux x86_64 cannot use this upstream graph because its pinned WASI SDK lacks an x86_64 Linux variant. No other platforms are claimed.

The host test target includes `TGCALLS_ALLOW_EXTERNAL_WASM_CORE=1` and `TGCALLS_ALLOW_TEST_KNOBS=1` intentionally for developer experiments. Scripts remove those exact flags before building a candidate shared wrapper. No production build may ship a test-enabled upstream target. The official standalone CLI is run separately in a no-egress test network namespace; it is not evidence for correct Rust destruction, so our own distinct-tone duplex test exercises normal stop/drop under a wall watchdog. The CI trial is blocked if graph verification, platform, PIC, native link, egress isolation, or source tests fail. Neither “CLI exited zero” nor the isolated C ABI fixture suffices to release.
