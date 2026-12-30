# Native artifact reuse (source-only preparation)

The official reference engine and its dependencies are expensive to compile.
The existing candidate workflow already creates an internal package and checks
a clean consumer. This extension prepares a bounded archive with exact
producer identity, using the same packaging code, exact ABI header/lock
files, and explicit Linux ARM64 checks. **It does not enable cross-run artifact
reuse, artifact upload, linked-object caching, distribution, or release.**
The current default and candidate workflows are unchanged.

## Internal producer/consumer trial

A future reviewed revision of the candidate workflow on ordinary Ubuntu ARM64
can call the following after the actual official shim and synthetic duplex
have passed. The checked-out wrapper commit must equal `GITHUB_SHA`. The
producer's actual workflow, repository, run ID and attempt are recorded; the
existing package manifest remains the single source for upstream locks, ELF
requirements, library size and payload checksums.

```sh
python3 scripts/native-artifact.py produce "$TGCALLS_NATIVE_LIB_DIR/libtgcalls_native_shim.so" "$RUNNER_TEMP/native-internal.tar.gz"
# Use the archive SHA256 emitted by the verified producer, not a digest
# supplied by an untrusted archive's own manifest.
python3 scripts/native-artifact.py verify "$RUNNER_TEMP/native-internal.tar.gz" "$RUNNER_TEMP/verified-native" \
  --expected-sha256 "$TRUSTED_ARCHIVE_SHA256" --expected-commit "$GITHUB_SHA" \
  --expected-run-id "$GITHUB_RUN_ID" --expected-run-attempt "$GITHUB_RUN_ATTEMPT" --purpose internal
```

The verifier requires a fresh output directory in the controlled runner temp
space, exact bounded regular-file inventory, archive digest, all payload
hashes, wrapper commit/run/attempt/workflow identity, upstream locks and
ABI3 header equal to the pinned checkout, ARM64 ELF and exact exports,
ELF dependency and symbol-version equality, and the pinned Rust toolchain.
It never executes unverified native code. Internal mode is limited to the
same run and attempt, not a way to consume another run. The current tests
use synthetic archive bytes and mocked ELF inspection, not a newly built
native artifact.

## Future H1 consumer (disabled)

After independent compliance approval and a verified native producer,
a consumer should acquire an exact immutable artifact with trusted GitHub
repository, workflow, reviewed producer head, successful conclusion,
run ID **and attempt**, artifact ID, size, and independently recorded
archive SHA256. Verify API metadata before download (by exact IDs; never
"latest", a mutable branch, arbitrary file URL, or artifact name alone).
GitHub's artifact ZIP digest and the inner archive SHA256 are separate.
The extraction helper deliberately does not fetch network content, grant
credentials, or claim that an untrusted manifest establishes authenticity.
The expected archive digest must come from the trusted producer evidence.

Before linking, the consumer uses a pinned wrapper checkout matching its
Cargo dependency and calls the same verifier with `--purpose cross-run`.
**Today that command fails before reading the archive.** There is no
automatic fallback to an older ABI or unrelated artifact, and no publication
approval from setting an environment variable or editing a manifest. After
a future reviewed gate change, the H1 consumer would set
`TGCALLS_NATIVE_LIB_DIR` to the newly verified directory, compile against
the exact wrapper pin, and run the existing isolated namespace/watchdog
and synthetic test. This replaces the expensive native build only; it does
not replace real per-consumer verification.

## Why the gate stays OFF

The current package includes wrapper LGPL/GPL notices and locks, not the
complete linked notice, corresponding-source and relink bundle. Prior
pre-ABI3 Linux evidence in `diagnostic/linux-native` (run 52559981723)
contains a generated FFmpeg config (GPL/NONFREE/VERSION3 all zero in that
run), actual build graph/map, 835 archive member references, and candidate
notice/source inventories. That is useful investigation evidence, not
approval or proof for current ABI3. Reuse its collector for the exact
new build; do not assume identical linked dependencies.

Required before any binary upload/cache/distribution: independent review
of exact ABI3 link map and actual directly linked objects, generated FFmpeg
configuration and codec license/patent obligations, complete upstream
license and embedded copyright terms, source/patch/build correspondence
including external modules and relinking rights. In particular, prior
notice discovery was not complete for embedded OpenH264, RNNoise and CRC32C
terms; SVT-AV1 separate patent notices also need review. Include applicable
LGPL compliance, license texts and notices without obscuring linked
dependency restrictions. No `actions/upload-artifact` or reusable native
binary cache is added by this source-only patch.
