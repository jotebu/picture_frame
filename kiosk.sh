#!/bin/bash
set -eu
until curl -fsS --max-time 3 http://127.0.0.1:8080/health >/dev/null; do sleep 2; done
python3 /opt/picture-frame/current/deploy/hdmi.py &
exec chromium --kiosk --ozone-platform=wayland --no-first-run --no-default-browser-check \
  --disable-session-crashed-bubble --hide-crash-restore-bubble --disable-infobars \
  --disable-translate --disable-background-networking --autoplay-policy=no-user-gesture-required \
  --user-data-dir="$XDG_RUNTIME_DIR/frame-profile" http://127.0.0.1:8080/show
