#!/bin/bash
set -euo pipefail
base=/opt/picture-frame
status=/run/picture-frame-update/status
old=$(readlink -f "$base/current")
switch_release() {
    ln -sfn "$1" "$base/next"
    mv -Tf "$base/next" "$base/current"
}
rollback() {
    echo 'Update fehlgeschlagen. Vorherige Version bleibt aktiv.' > "$status"
    if [[ $(readlink -f "$base/current") != "$old" ]]; then
        switch_release "$old"
        systemctl restart picture-frame
    fi
}
trap rollback ERR
echo 'GitHub wird geprüft …' > "$status"
export GIT_TERMINAL_PROMPT=0
new=$(mktemp -d "$base/release.XXXXXXXX")
chmod 755 "$new"
git clone --quiet --depth 1 --branch main https://github.com/jotebu/picture_frame.git "$new"
cd "$new"
test -s VERSION
test -s web/show.js
test -s web/index.html
python3 -m py_compile app.py
for file in *.sh; do bash -n "$file"; done
if diff -qr "$old/web" web >/dev/null && diff -qr "$old/deploy" deploy >/dev/null &&
   cmp -s "$old/app.py" app.py && cmp -s "$old/VERSION" VERSION &&
   cmp -s "$old/update.sh" update.sh && cmp -s "$old/kiosk.sh" kiosk.sh; then
    echo "Version $(cat VERSION) ist aktuell." > "$status"
    find "$new" -depth -delete
    exit 0
fi
runuser -u framebilder -- python3 -B -m unittest -v test_frame test_wifi
echo 'Anwendung wird neu gestartet …' > "$status"
switch_release "$new"
systemctl restart picture-frame
for attempt in {1..25}; do
    if curl -fsS --max-time 2 http://127.0.0.1:8080/health | grep -q '"ready":true'; then
        ln -sfn "$old" "$base/previous"
        echo "Version $(cat VERSION) installiert." > "$status"
        exit 0
    fi
    sleep 1
done
false
