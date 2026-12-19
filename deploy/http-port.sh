#!/bin/bash
set -euo pipefail
listeners=$(ss -H -ltn 'sport = :80')
if [[ -n $listeners ]]; then
    echo 'Port 80 wird bereits verwendet. Dashboard bleibt auf Port 8080 erreichbar.' >&2
    exit 1
fi
# Only local destinations on the Pi. Keep the existing setup AP rule independent.
nft -f - <<'RULES'
add table ip frame_http
flush table ip frame_http
add chain ip frame_http dashboard { type nat hook prerouting priority dstnat; policy accept; }
add rule ip frame_http dashboard iifname { "eth0", "wlan0" } ip daddr != 192.168.4.1 fib daddr type local tcp dport 80 redirect to :8080
RULES
