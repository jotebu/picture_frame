#!/bin/bash
set -euo pipefail
cd /opt/picture-frame/current
python3 -IB deploy/wifi.py --check
target=/usr/local/lib/picture-frame/wifi.py
install -m 644 deploy/wifi.py "$target.new"
mv -f "$target.new" "$target"
systemctl restart frame-wifi
systemctl is-active frame-wifi
