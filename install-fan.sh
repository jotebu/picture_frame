#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
[[ $EUID -eq 0 ]] || exec sudo bash ./install-fan.sh
id framebilder >/dev/null
rule=$(mktemp)
trap 'rm -f -- "$rule"' EXIT
echo 'framebilder ALL=(root) NOPASSWD: /usr/local/sbin/frame-fan quiet, /usr/local/sbin/frame-fan standard, /usr/local/sbin/frame-fan performance' > "$rule"
visudo -cf "$rule"
install -m 755 deploy/fan.py /usr/local/sbin/frame-fan
install -m 440 "$rule" /etc/sudoers.d/picture-frame-fan
echo 'Lüfterprofile eingerichtet. Die bisherige Regelung bleibt aktiv.'
