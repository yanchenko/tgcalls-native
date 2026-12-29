# Upstream provenance

Production API source is pinned to Telegram Desktop's released **v7.5.4** (2026-12-22), commit `be80088b699f1e9e3f1a1c1f9cc7302d97978441`, not an unreleased tgcalls HEAD.

- Desktop gitlink path: `Telegram/ThirdParty/tgcalls`; verified official URL from the tag's `.gitmodules`.
- Official TelegramMessenger/tgcalls gitlink: `4f025c69cf3001c7bfac995264b9bba29c26612c`.
- Desktop WebRTC M159 fork: `desktop-app/tg_owt b0f60203a4348eb4062346a18276170a499f9234`; same revision in release tag's prepare.py, centos Dockerfile, Snap and macOS workflow.
- Native private audio interfaces checked against this tgcalls revision: `Instance.h`, `FakeAudioDeviceModule.h`, `AudioFrame.h`, `v2/InstanceV2ReferenceImpl.h`.
- The official no-account test CLI is present in this same tgcalls revision under `tools/cli`. Its Bazel graph belongs to Telegram-iOS; that build graph and its WebRTC revision must be pinned separately. Do not imply that the Telegram-iOS dependencies equal Desktop's tg_owt revision.

Primary evidence: [release](https://github.com/telegramdesktop/tdesktop/releases/tag/v7.5.4), [gitlink change](https://github.com/telegramdesktop/tdesktop/commit/a545a54c6e9b9ea6c3bfb8546eeae2aba7eccceb), [unchanged through release](https://github.com/telegramdesktop/tdesktop/compare/a545a54c6e9b9ea6c3bfb8546eeae2aba7eccceb...v7.5.4), [matching WebRTC pin](https://github.com/telegramdesktop/tdesktop/blob/v7.5.4/Telegram/build/prepare/prepare.py), [engine](https://github.com/TelegramMessenger/tgcalls/tree/4f025c69cf3001c7bfac995264b9bba29c26612c), [synthetic P2P CLI](https://github.com/TelegramMessenger/tgcalls/blob/4f025c69cf3001c7bfac995264b9bba29c26612c/tools/cli/main.cpp).

The release-discovery job may propose a new lock based on a later official stable Desktop release. It cannot change the lock on its own, build an arbitrary branch head, or publish a crate.
