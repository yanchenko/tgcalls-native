# Historical lock reconstruction (rehearsal only)

The two JSON snapshots here are exact deterministic discovery output, fetched
from official released source tags and their build config files on 2026-12-29.
They are not active build locks, released wrapper versions, or native CI
successes.

```sh
python3 scripts/discover-release.py --tag v7.5.2 | diff -u docs/rehearsal/v7.5.2.json -
python3 scripts/discover-release.py --tag v7.5.3 | diff -u docs/rehearsal/v7.5.3.json -
python3 scripts/discover-release.py --tag v7.5.4 | diff -u upstream-lock.json -
```

Both older tags have distinct tgcalls gitlinks; v7.5.2 also has a different
Desktop WebRTC pin. Use these as successive inputs to the isolated candidate
branch workflow. Validate graph compatibility and independence again each
time. The current latest active lock is unchanged. The latest CLI built but
failed its synthetic runtime gate, so earlier native builds and actual
package dry-run remain blocked until that diagnosis and gate are resolved.
No crate versions have been published; the candidate manifests stay disabled.
