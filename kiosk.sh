#!/bin/bash
set -eu
if [[ -n ${WAYLAND_DISPLAY:-} ]]; then
    GDK_BACKEND=wayland python3 /opt/picture-frame/current/deploy/boot-cover.py &
fi
until curl -fsS --max-time 3 http://127.0.0.1:8080/health >/dev/null; do sleep 2; done
# This profile is exclusively for the local, login-free player.
umask 077
profile="${XDG_RUNTIME_DIR:?}/frame-display"
mkdir -p "$profile/Default"
cat > "$profile/Default/Preferences" <<'PREFS'
{
  "translate": {"enabled": false},
  "credentials_enable_service": false,
  "autofill": {"profile_enabled": false, "credit_card_enabled": false},
  "profile": {
    "password_manager_enabled": false,
    "exit_type": "Normal",
    "exited_cleanly": true,
    "default_content_setting_values": {"notifications": 2, "geolocation": 2}
  }
}
PREFS
python3 /opt/picture-frame/current/deploy/hdmi.py &
exec chromium --kiosk --ozone-platform=wayland --no-first-run --no-default-browser-check \
  --disable-session-crashed-bubble --hide-crash-restore-bubble --disable-infobars \
  --password-store=basic --disable-sync --disable-extensions --noerrdialogs \
  --disable-notifications --disable-features=Translate,TranslateUI,MediaRouter \
  --disable-translate --disable-background-networking --autoplay-policy=no-user-gesture-required \
  --user-data-dir="$profile" http://127.0.0.1:8080/show
