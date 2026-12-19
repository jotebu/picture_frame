#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
[[ $EUID -eq 0 ]] || exec sudo bash ./install-remote.sh "$@"
cfg=/etc/picture-frame-remote.host
current=/opt/picture-frame/current
host=${1:-}
if [[ -f $cfg ]]; then
    saved=$(cat "$cfg")
    if [[ -n $host && $saved != "$host" ]]; then
        echo 'Serverwechsel gesperrt. Vorher die bestehende Kopplung lokal entfernen.'
        exit 1
    fi
    host=$saved
fi
[[ $host =~ ^[a-z0-9][a-z0-9.-]*\.[a-z]{2,63}$ && ${#host} -le 253 && $host != *..* ]] ||
    { echo 'Aufruf: sudo bash install-remote.sh HOSTNAME (ohne https:// und Port)'; exit 1; }
[[ -f $current/deploy/frame_remote.py ]] || { echo 'Bitte zuerst das Bilderrahmen-Update installieren.'; exit 1; }
if systemctl is-active --quiet bilderrahmen-wss@agent.service || systemctl is-enabled --quiet bilderrahmen-wss@agent.service; then
    echo 'Der separate WSS-Agent ist noch aktiv. Zuerst sudo systemctl disable --now bilderrahmen-wss@agent ausführen.'
    exit 1
fi
if ! /usr/bin/python3 -I -c 'import aiohttp, yarl' 2>/dev/null; then
    apt-get update
    apt-get install -y --no-install-recommends python3-aiohttp ca-certificates
fi
(cd "$current" && runuser -u framebilder -- /usr/bin/python3 -B -m unittest -v test_remote)
install -m 644 "$current/deploy/frame-remote.service" /etc/systemd/system/
printf '%s\n' "$host" > "$cfg"
chmod 644 "$cfg"
systemctl daemon-reload
systemctl enable frame-remote.service
systemctl restart frame-remote.service
for attempt in {1..15}; do
    if systemctl is-active --quiet frame-remote && [[ -s /run/frame-remote/status ]]; then
        echo 'Fernzugriffsdienst bereit. Kopplung unter Einstellungen → Netzwerk.'
        exit 0
    fi
    sleep 1
done
journalctl -u frame-remote -n 10 --no-pager
exit 1
