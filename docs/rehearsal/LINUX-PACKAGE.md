# Package and clean consumer, internal-only validation

Diagnostic run 52533330978 passed official CLI and real Rust native
two-way audio. Its Linux AArch64 shared library was 81,367,280 bytes.
That runner did not upload any binary. Do not claim a reusable download
from that run.

The next candidate repeats native validation, creates one deterministic
internal tar.gz from the **same verified library bytes**, prints archive
size and SHA-256, source commit, target, ABI and per-file hashes, ELF
NEEDED dependencies and symbol-version requirements. Archive entries
have fixed order, ownership, mode and timestamps. Deterministic packaging
does not prove reproducible native compilation. It includes this project's
license texts and provenance, but is marked internal-only: it is not a
complete corresponding-source package or final third-party notice set.

The same disposable CI worker then unpacks this archive, verifies every
listed hash, makes a fresh source-only copy from Git with a fresh Cargo
target, compiles only the Rust consumer and reruns the actual isolated
two-way audio test. No upstream native source or build tool is needed by
that consumer. This is a clean directory consumer test, **not yet** a
separate worker, distro floor test, or native distribution.

## Before user-downloadable artifact

The native build captures resolved Bazel CppLink action input paths
under its actual pinned compiler settings and exact upstream source
submodule state. The diagnostic prints only path inventory and commits,
not raw action environment or command lines. Review each dependency,
including statically linked codecs and C++ runtime, license terms,
source versions and any patches. Build a notices and corresponding
source/relink record against the actual graph (including external Bazel
modules), and verify the completeness of the link input inventory.
Record exact reproducer, build inputs and replacement mechanism, ensure
access to required corresponding source under the applicable licenses.
Then independent license reviewer must explicitly approve distribution.
No binary is uploaded before that review. See
[GNU LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html) and
[GNU GPLv3 section 6](https://www.gnu.org/licenses/gpl-3.0.html#section6);
this is an engineering gate, not a legal conclusion.

Once approved, add a separately reviewed artifact upload and an independent
clean runner consumer job downloading the exact immutable archive,
verifying checksums and manifest, compiling only the Rust consumer and
executing offline synthetic two-way PCM under egress-denied isolation.
Never rebuild tgcalls from the consumer job. Retain Linux-only standard
runner restriction. Mac native coverage remains open. No crates.io or
public native release yet.

## Rehearsal

The historical v7.5.2 and v7.5.3 lock snapshots are in this directory.
After packaging and distribution compliance are verified on v7.5.4,
rehearse earlier tags separately in oldest-to-newest order with actual
native tests, exact provenance, independent review and package dry-run;
never downgrade main or publish placeholder crates.
