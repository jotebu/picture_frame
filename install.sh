#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [[ $EUID -ne 0 ]]; then exec sudo bash ./install.sh "$@"; fi
preset=no
if [[ ${1:-} == --hotspot-key-stdin ]]; then
    IFS= read -r key || { echo 'Hotspot-Schlüssel fehlt.'; exit 1; }
    if ! printf '%s\n' "$key" | LC_ALL=C grep -Exq '[ -~]{12,63}'; then
        echo 'Hotspot-Schlüssel muss 12–63 druckbare ASCII-Zeichen enthalten.'
        exit 1
    fi
    preset=yes
    if [[ -t 1 ]]; then exec </dev/tty; fi
fi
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
apt-get update
apt-get install -y poppler-utils python3-cryptography python3-fastapi python3-aiohttp ca-certificates python3-httpx python3-uvicorn python3-pil wlr-randr chromium ffmpeg util-linux curl git sudo avahi-daemon network-manager python3-dbus dnsmasq-base iw nftables plymouth plymouth-themes imagemagick initramfs-tools python3-gi gir1.2-gdkpixbuf-2.0 librsvg2-common python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1
systemctl enable --now NetworkManager
if ! iw reg get | grep -Eq 'country [A-Z]{2}:'; then
    read -rp 'WLAN-Ländercode für den Betriebsort [DE]: ' country
    country=$(printf '%s' "$country" | tr '[:lower:]' '[:upper:]')
    country=${country:-DE}
    [[ $country =~ ^[A-Z]{2}$ ]] || exit 1
    raspi-config nonint do_wifi_country "$country"
fi
nmcli radio wifi on
nmcli device show wlan0 >/dev/null
install -d -m 700 /etc/picture-frame
if [[ $preset == yes ]]; then
    (umask 077; printf '%s\n' "$key" > /etc/picture-frame/hotspot.key)
    chmod 600 /etc/picture-frame/hotspot.key
    unset key
elif [[ ! -s /etc/picture-frame/hotspot.key ]]; then
    while true; do
        IFS= read -rsp 'Eigenes Passwort für Bilderrahmen-Setup (12–63 ASCII-Zeichen): ' key
        echo
        IFS= read -rsp 'Passwort wiederholen: ' repeat
        echo
        if [[ "$key" == "$repeat" ]] && printf '%s\n' "$key" | LC_ALL=C grep -Eq '^[ -~]{12,63}$'; then
            (umask 077; printf '%s\n' "$key" > /etc/picture-frame/hotspot.key)
            unset key repeat
            break
        fi
        echo 'Passwörter müssen übereinstimmen und 12–63 druckbare ASCII-Zeichen enthalten.'
    done
fi
install -d -m 755 "$base" /etc/systemd/user
if ! id framebilder >/dev/null 2>&1; then
    useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin framebilder
fi
touch "$base/installed"
install -d -o framebilder -g framebilder -m 700 "$data" "$data/bilder" "$data/cache"
release=$(mktemp -d "$base/release.XXXXXXXX")
chmod 755 "$release"
cp -R app.py VERSION web deploy test_frame.py test_wifi.py test_remote.py *.sh "$release/"
chmod -R a+rX "$release"
(cd "$release"; runuser -u framebilder -- python3 -B -m unittest -v test_frame test_wifi test_remote)
python3 -IB "$release/deploy/wifi.py" --check
install -d -m 755 /usr/local/lib/picture-frame
install -m 644 deploy/wifi.py /usr/local/lib/picture-frame/wifi.py
install -m 644 deploy/frame-wifi.service /etc/systemd/system/
bash ./install-fan.sh
install -m 755 deploy/frame-control /usr/local/sbin/frame-control
install -m 644 deploy/picture-frame*.service /etc/systemd/system/
install -m 644 deploy/frame-kiosk.service /etc/systemd/user/
echo 'framebilder ALL=(root) NOPASSWD: /usr/local/sbin/frame-control hostname, /usr/local/sbin/frame-control update, /usr/local/sbin/frame-control reboot' > "$base/sudoers"
visudo -cf "$base/sudoers"
install -m 440 "$base/sudoers" /etc/sudoers.d/picture-frame
if [[ ! -f $data/users.json && ! -f $data/setup-code ]]; then
    runuser -u framebilder -- python3 -I -c 'import secrets, pathlib, os; os.umask(0o077); pathlib.Path("/var/lib/picture-frame/setup-code").write_text(secrets.token_urlsafe(16))'
fi
ln -sfn "$release" "$base/current"
systemctl daemon-reload
systemctl enable picture-frame avahi-daemon frame-wifi
systemctl restart picture-frame avahi-daemon frame-wifi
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
runuser -u "$desktop" -- python3 "$release/deploy/start_profile.py"
curl --retry 10 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:8080/health
echo
echo 'Ohne Standort-WLAN nach rund 60 Sekunden mit Bilderrahmen-Setup verbinden.'
echo 'Setup-Dashboard http://192.168.4.1'
if ! bash "$release/install-http.sh"; then
    echo "Port 80 nicht eingerichtet. Dashboard http://$(hostname).local:8080" >&2
fi
if [[ -f $data/setup-code ]]; then echo "Einrichtungscode: $(cat "$data/setup-code")"; fi
bash ./install-splash.sh --packages-installed
if [[ -n ${FRAME_REMOTE_HOST:-} || -f /etc/picture-frame-remote.host ]]; then
    bash "$release/install-remote.sh" "${FRAME_REMOTE_HOST:-}"
fi
echo 'Installation abgeschlossen. Bitte mit sudo reboot neu starten.'
