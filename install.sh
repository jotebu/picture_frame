#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [[ $EUID -ne 0 ]]; then exec sudo bash ./install.sh; fi
desktop=$(id -nu 1000)
home=$(getent passwd "$desktop" | cut -d: -f6)
base=/opt/picture-frame
data=/var/lib/picture-frame
. /etc/os-release
if [[ $VERSION_CODENAME != trixie || ! -x /usr/bin/labwc || ! -x /usr/bin/raspi-config ]]; then
    echo 'Bitte Raspberry Pi OS Trixie mit Desktop und labwc verwenden.'
    exit 1
fi
if id framebilder >/dev/null 2>&1 && [[ ! -f $base/installed ]]; then
    echo 'Benutzer framebilder existiert bereits. Installation abgebrochen.'
    exit 1
fi
if [[ ! -f $data/auth.json ]]; then
    read -rsp 'Neues Passwort für Dashboard und Samba (12–100 Zeichen): ' secret; echo
    read -rsp 'Passwort wiederholen: ' verify; echo
    if [[ "$secret" != "$verify" || $(printf %s "$secret" | wc -m) -lt 12 || $(printf %s "$secret" | wc -m) -gt 100 ]]; then
        echo 'Passwörter stimmen nicht überein oder Länge ungültig.'
        exit 1
    fi
fi
apt-get update
apt-get install -y python3-fastapi python3-uvicorn python3-pil chromium ffmpeg samba curl git sudo avahi-daemon
install -d -m 755 "$base" /etc/systemd/user
if ! id framebilder >/dev/null 2>&1; then
    useradd --system --user-group --home-dir "$data" --shell /usr/sbin/nologin framebilder
fi
touch "$base/installed"
install -d -o framebilder -g framebilder -m 700 "$data" "$data/bilder" "$data/cache"
release=$(mktemp -d "$base/release.XXXXXXXX")
chmod 755 "$release"
cp -R app.py VERSION web deploy *.sh "$release/"
chmod -R a+rX "$release"
install -m 755 deploy/frame-control /usr/local/sbin/frame-control
install -m 644 deploy/picture-frame*.service /etc/systemd/system/
install -m 644 deploy/frame-kiosk.service /etc/systemd/user/
echo 'framebilder ALL=(root) NOPASSWD: /usr/local/sbin/frame-control password, /usr/local/sbin/frame-control hostname, /usr/local/sbin/frame-control update, /usr/local/sbin/frame-control reboot' > "$base/sudoers"
visudo -cf "$base/sudoers"
install -m 440 "$base/sudoers" /etc/sudoers.d/picture-frame
if [[ ! -f $data/auth.json ]]; then
    printf %s "$secret" | /usr/local/sbin/frame-control password
    (cd "$release"; printf %s "$secret" | runuser -u framebilder -- python3 -B -c 'import app,sys; app.set_password(sys.stdin.read())')
    unset secret verify
fi
conf=/etc/samba/smb.conf
if ! grep -q '^# picture_frame managed$' "$conf"; then
    if grep -Eiq '^[[:space:]]*\[Bilder\]' "$conf"; then echo 'Freigabe Bilder bereits vorhanden.'; exit 1; fi
    cp -a "$conf" "$base/smb.conf.before"
    cat >> "$conf" <<'EOF'

# picture_frame managed
[Bilder]
    path = /var/lib/picture-frame/bilder
    valid users = framebilder
    guest ok = no
    read only = no
    follow symlinks = no
    create mask = 0660
    directory mask = 0770
    wide links = no
EOF
fi
testparm -s "$conf" >/dev/null
ln -sfn "$release" "$base/current"
systemctl daemon-reload
systemctl enable picture-frame smbd avahi-daemon
systemctl restart picture-frame smbd avahi-daemon
raspi-config nonint do_boot_behaviour B4
raspi-config nonint do_blanking 1
runuser -u "$desktop" -- mkdir -p "$home/.config/labwc"
autostart="$home/.config/labwc/autostart"
if ! grep -qs 'frame-kiosk.service' "$autostart"; then
    runuser -u "$desktop" -- tee -a "$autostart" >/dev/null <<'EOF'

# picture_frame
(systemctl --user import-environment WAYLAND_DISPLAY DISPLAY XDG_RUNTIME_DIR; systemctl --user daemon-reload; systemctl --user restart frame-kiosk.service) &
EOF
fi
curl --retry 10 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:8080/health
echo
echo "Dashboard http://$(hostname).local:8080 · Samba-Benutzer framebilder"
echo 'Installation abgeschlossen. Bitte mit sudo reboot neu starten.'
