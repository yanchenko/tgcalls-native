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
    # The pinned WebRTC port allocator ignores loopback by default.
    # Create a non-loopback, peerless interface only inside this new namespace.
    test "$(ip -o link show | cut -d" " -f2)" = lo:
    ip link add eth0 type dummy
    ip addr add 192.0.2.1/32 dev eth0
    ip link set eth0 up
    # A dummy interface has no external peer. Verify exact interface inventory
    # and device type, then prove there is no route to external test addresses.
    test "$(ip -o link show | cut -d" " -f2 | sort | paste -sd, -)" = eth0:,lo:
    ip -d link show dev eth0 | grep -qw dummy
    test -z "$(ip route show default)"
    test -z "$(ip -6 route show default)"
    if ip -4 route get 203.0.113.2 >/dev/null 2>&1; then exit 1; fi
    if ip -6 route get 2001:db8::2 >/dev/null 2>&1; then exit 1; fi
    exec setpriv --reuid "$uid" --regid "$gid" --clear-groups \
        --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
        env -i PATH=/usr/bin:/bin HOME=/nonexistent LD_LIBRARY_PATH="$libdir" timeout --kill-after=5s "$seconds" "$@"
' bash "$uid" "$gid" "$seconds" "${TGCALLS_NATIVE_LIB_DIR:-}" "$@"
