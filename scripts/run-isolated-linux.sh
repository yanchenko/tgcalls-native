#!/usr/bin/env bash
# Test locally generated data only, with no external network interface/route.
# Must be a disposable Linux CI host, not a shared production/user machine.
set -euo pipefail
[[ "$(uname -s)" = Linux ]]
[[ $# -ge 2 ]]
seconds="$1"; shift
[[ "$seconds" =~ ^[1-9][0-9]*$ ]]
uid="$(id -u)"; gid="$(id -g)"
sudo unshare --net --fork --kill-child -- bash -euo pipefail -c '
    uid="$1"; gid="$2"; seconds="$3"; libdir="$4"; shift 4
    ip link set lo up
    test "$(ip -o link show | cut -d" " -f2)" = lo:
    test -z "$(ip route show default)"
    test -z "$(ip -6 route show default)"
    exec setpriv --reuid "$uid" --regid "$gid" --clear-groups \
        --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
        env -i PATH=/usr/bin:/bin HOME=/nonexistent LD_LIBRARY_PATH="$libdir" timeout --kill-after=5s "$seconds" "$@"
' bash "$uid" "$gid" "$seconds" "${TGCALLS_NATIVE_LIB_DIR:-}" "$@"
