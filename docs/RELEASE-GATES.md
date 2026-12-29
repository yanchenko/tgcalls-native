# Release gates (all outstanding except isolated ABI fixture)

- Official stable client source lock validated; candidate iOS graph must build for target host, no test-only flags in wrapper.
- CLI synthetic no-account loopback and separate Rust passing opposite-tone frames, expected state and return, exact native stop/drop; run under proven no-egress IP network isolation (not a general filesystem/Unix-socket sandbox), dropped privileges and sanitized environment, with wall watchdog. CLI deliberately skips normal static destructor cleanup: not proof of Rust lifetime safety.
- macOS ARM64: native link trial only until no-egress test isolation has been implemented and independently validated. Linux ARM64: candidate workflow may verify own duplex. Linux x86_64 currently unsupported by this upstream WASI graph.
- Run independent review, ABI/version compatibility, exact exported symbol inventory and dynamic dependency/SBOM/license/source-offer check; no binary distribution before these pass.
- `cargo package -p tgcalls-native-sys --locked` locally (never uploads). Package the wrapper after sys version is actually resolvable in registry; before that, use package file inventory and fixture tests, not a fake published dependency.
- Keep both manifests `publish = false` until native verification, license review and release approval. First crates.io release requires an authenticated API-token publish (trusted publishing cannot bootstrap a name); thereafter configure protected environment OIDC workflow within the user's account. No tokens in repository.
- Then publish sys before wrapper, dry-run with exact tagged source and actual link artifact, verify registry versions and package contents. No automatic release on upstream discovery.
