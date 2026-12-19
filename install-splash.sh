#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
[[ $EUID -eq 0 ]] || exec sudo bash ./install-splash.sh "$@"
cmd=/boot/firmware/cmdline.txt
theme=/usr/share/plymouth/themes/picture-frame
backup=/var/backups/picture-frame-splash
hook=/etc/initramfs-tools/hooks/picture-frame-logo
[[ -s $cmd && -s web/boot.png ]] || { echo 'Bootpartition oder Startbild fehlt.'; exit 1; }
# Check the actual firmware partition, not just a generic /boot/initrd.img-*.
firmware_image=/boot/firmware/initramfs8
if grep -aq 'Raspberry Pi 5' /proc/device-tree/model && [[ -s /boot/firmware/kernel_2712.img ]]; then
    firmware_image=/boot/firmware/initramfs_2712
fi
if [[ ${1:-} == --check ]]; then
    echo "Kernel: $(uname -r)"
    echo "Aktive Bootparameter:"
    tr ' ' '\n' </proc/cmdline | grep -E '^(quiet|splash|fullscreen_logo|plymouth\.|vt\.global_cursor)' || true
    echo "Bootkonfiguration:"
    grep -E '^(auto_initramfs|initramfs|kernel=)' /boot/firmware/config.txt || true
    echo "Plymouth: $(plymouth-set-default-theme)"
    echo "Erwartetes Standard-Startabbild: $firmware_image"
    lsinitramfs "$firmware_image" | grep -E '(firmware/picture-frame.tga|themes/picture-frame/boot.png)$'
    exit 0
fi
if [[ ${1:-} == --restore ]]; then
    test -s "$backup/cmdline.txt"
    test -s "$backup/theme"
    if ! cmp -s "$cmd" "$backup/applied"; then
        echo 'Bootparameter wurden später geändert. Sicherung manuell vergleichen.'
        exit 1
    fi
    plymouth-set-default-theme "$(cat "$backup/theme")"
    cp "$backup/cmdline.txt" "$cmd"
    rm -f "$hook"
    update-initramfs -u -k all
    echo 'Vorherige Startkonfiguration wiederhergestellt.'
    exit 0
fi
if [[ -f /etc/crypttab ]] && grep -Eq '^[[:space:]]*[^#[:space:]]' /etc/crypttab; then
    echo 'Verschlüsselte Laufwerke erkannt. Bestehende Startabfragen bleiben erhalten.'
    exit 1
fi
if [[ ${1:-} != --packages-installed ]]; then
    apt-get update
    apt-get install -y plymouth plymouth-themes imagemagick initramfs-tools python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1
fi
install -d -m 700 "$backup"
if [[ ! -s $backup/cmdline.txt ]]; then
    cp "$cmd" "$backup/cmdline.txt"
    plymouth-set-default-theme > "$backup/theme"
fi
test -s "$backup/theme"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/logo.tga" "$tmp/dot.png" "$tmp/next" "$tmp/old" "$tmp/list"; rmdir "$tmp"' EXIT
cp "$cmd" "$tmp/old"
# Make the early kernel image in the Raspberry Pi 24-bit TGA format.
convert web/boot.png -resize 1920x1080 -background '#020e37' -gravity center -extent 1920x1080 \
    -colors 224 -depth 8 -type TrueColor -alpha off -compress none -define tga:bits-per-sample=8 "$tmp/logo.tga"
convert -size 64x64 xc:none -fill '#00eff7' -draw 'circle 32,32 32,1' PNG32:"$tmp/dot.png"
# Preserve root=, partition IDs and all unrelated kernel parameters.
python3 -I - "$tmp/old" "$tmp/next" <<'PY'
from pathlib import Path
import re, sys
line = Path(sys.argv[1]).read_text().strip()
if not re.search(r'(?:^|\s)root=\S+', line) or '\n' in line:
    raise SystemExit("Unerwartete Bootparameter. Keine Änderung.")
line = re.sub(r'(?<!\S)(?:console=tty1|quiet|splash|plymouth\.ignore-serial-consoles|(?:plymouth\.splash_delay|vt\.global_cursor_default|fullscreen_logo_name|fullscreen_logo|systemd\.show_status)=\S+)(?!\S)', '', line)
Path(sys.argv[2]).write_text(line.strip() + ' splash plymouth.splash_delay=0 plymouth.ignore-serial-consoles systemd.show_status=false vt.global_cursor_default=0 fullscreen_logo_name=picture-frame.tga fullscreen_logo=1\n')
PY
install -d "$theme" /etc/initramfs-tools/hooks /lib/firmware
install -m 644 deploy/picture-frame.plymouth deploy/picture-frame.script web/boot.png "$tmp/dot.png" "$theme/"
install -m 644 "$tmp/logo.tga" /lib/firmware/picture-frame.tga
cat > "$hook" <<'HOOK'
#!/bin/sh
set -eu
[ "${1:-}" != prereqs ] || exit 0
. /usr/share/initramfs-tools/hook-functions
copy_file firmware /lib/firmware/picture-frame.tga || test -f "$DESTDIR/lib/firmware/picture-frame.tga"
HOOK
chmod 755 "$hook"
old_theme=$(plymouth-set-default-theme)
trap 'plymouth-set-default-theme "$old_theme"; echo "Startbild konnte nicht aktiviert werden." >&2' ERR
plymouth-set-default-theme picture-frame
update-initramfs -u -k all
if [[ ! -s $firmware_image ]]; then
    echo "Standard-Startabbild $firmware_image fehlt. Bootkonfiguration prüfen." >&2
    false
fi
lsinitramfs "$firmware_image" > "$tmp/list"
grep -q 'firmware/picture-frame.tga$' "$tmp/list"
grep -q 'themes/picture-frame/boot.png$' "$tmp/list"
cmp "$cmd" "$tmp/old"
cp "$tmp/next" "$backup/applied"
cp "$tmp/next" "$cmd.picture-frame-new"
mv -f "$cmd.picture-frame-new" "$cmd"
trap - ERR
echo 'Startbild B ist eingerichtet. Aktiv ab dem nächsten Neustart.'
