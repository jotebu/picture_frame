#!/bin/bash
set -euo pipefail
cd /opt/picture-frame/current
[[ $EUID -eq 0 ]] || exec sudo bash ./install-http.sh
install -m 644 deploy/frame-http.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now frame-http.service
nft list chain ip frame_http dashboard
echo "Dashboard im lokalen Netz unter http://$(hostname).local erreichbar."
