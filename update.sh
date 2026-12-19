#!/bin/bash
set -euo pipefail
base=/opt/picture-frame
runtime=/run/picture-frame-update
old=$(readlink -f "$base/current")
job=$(cat /proc/sys/kernel/random/uuid)
report() {
    printf '%s\n' "$2" > "$runtime/status.tmp"
    mv -f "$runtime/status.tmp" "$runtime/status"
    printf '%s %s\n' "$job" "$1" > "$runtime/progress.tmp"
    mv -f "$runtime/progress.tmp" "$runtime/progress"
}
switch_release() {
    ln -sfn "$1" "$base/next"
    mv -Tf "$base/next" "$base/current"
}
rollback() {
    trap - ERR
    if [[ $(readlink -f "$base/current") != "$old" ]]; then
        switch_release "$old"
        systemctl restart picture-frame
    fi
    report failed "$failure"
    exit 1
}
failure='Versionsprüfung fehlgeschlagen.'
trap rollback ERR
installed=$(cat "$old/VERSION")
pattern='^[0-9]+\.[0-9]+\.[0-9]+$'
[[ $installed =~ $pattern ]]
failure='Download fehlgeschlagen. Die bisherige Version bleibt aktiv.'
report downloading "Neue Version wird heruntergeladen …"
export GIT_TERMINAL_PROMPT=0
new=$(mktemp -d "$base/release.XXXXXXXX")
chmod 755 "$new"
git clone --quiet --depth 1 --branch main https://github.com/jotebu/picture_frame.git "$new"
cd "$new"
version=$(cat VERSION)
[[ $version =~ $pattern ]]
if ! dpkg --compare-versions "$version" gt "$installed"; then
    report current "Keine neue Version verfügbar. Version $installed ist installiert."
    exit 0
fi
failure='Prüfung fehlgeschlagen. Die bisherige Version bleibt aktiv.'
report testing "Version $version wird geprüft …"
test -s web/show.js
test -s web/index.html
python3 -m py_compile app.py deploy/frame_remote.py
for file in *.sh; do bash -n "$file"; done
runuser -u framebilder -- python3 -B -m unittest -v test_frame test_wifi
if [[ -f /etc/picture-frame-remote.host ]]; then
    runuser -u framebilder -- python3 -B -m unittest -v test_remote
fi
failure='Neustart fehlgeschlagen. Die vorherige Version wurde wieder aktiviert.'
report restarting 'Anwendung wird neu gestartet …'
switch_release "$new"
systemctl restart picture-frame
for attempt in {1..25}; do
    if curl -fsS --max-time 2 http://127.0.0.1:8080/health |
        python3 -c 'import json,sys; h=json.load(sys.stdin); sys.exit(not (h.get("ready") and h.get("version")==sys.argv[1]))' "$version"; then
        ln -sfn "$old" "$base/previous"
        report done "Version $version installiert."
        exit 0
    fi
    sleep 1
done
false
