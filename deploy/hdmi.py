"""Run in the unprivileged labwc session alongside Chromium."""
import json
import re
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SIZES = {"hd": "1280x720", "fhd": "1920x1080"}


def outputs(report):
    name = None
    modes = []
    for line in report.splitlines() + ["END"]:
        if line and not line[0].isspace():
            if name and any(m[3] for m in modes):
                yield name, modes
            name = re.match(r"HDMI-(?:A-)?\d+\b", line)
            name = name.group() if name else None
            modes = []
        match = re.match(r"\s+(\d+x\d+) px(?:, ([\d.]+) Hz)?", line)
        if name and match:
            modes.append((match[1], float(match[2] or 0), "preferred" in line, "current" in line))


def randr(*args):
    return subprocess.check_output(["wlr-randr", *args], timeout=4, text=True)


def apply(choice, rejected=None):
    output = next(outputs(randr()), None)
    if not output:
        if rejected is not None:
            rejected.clear()
        return "Kein aktiver HDMI-Ausgang"
    name, modes = output
    current = next(m for m in modes if m[3])
    preferred = next((m for m in modes if m[2]), current)
    matches = [m for m in modes if m[0] == SIZES.get(choice)]
    target = min(matches, key=lambda m: abs(m[1]-60), default=preferred)
    note = " · Wunschmodus nicht verfügbar" if choice in SIZES and not matches else ""
    key = (choice, name, tuple(modes))
    if rejected is not None and key in rejected:
        return rejected[key]
    if rejected is not None:
        rejected.clear()
    if target[:2] != current[:2]:
        mode = target[0] + ("@%.3fHz" % target[1] if target[1] else "")
        try:
            randr("--output", name, "--mode", mode)
        except subprocess.CalledProcessError:
            note = " · Wechsel abgelehnt"
        modes = dict(outputs(randr())).get(name, [])
        current = next((m for m in modes if m[3]), None)
        if not current:
            return "Kein aktiver HDMI-Ausgang"
        if current[:2] != target[:2]:
            note = " · Wechsel nicht übernommen"
    result = f"{name} · {current[0]} · {current[1]:g} Hz{note}"
    if rejected is not None and current[:2] != target[:2]:
        rejected[key] = result
    return result


def main():
    rejected = {}
    status = ""
    while True:
        try:
            url = "http://127.0.0.1:8080/hdmi?" + urlencode({"status": status})
            with urlopen(Request(url, data=b"", headers={"X-Frame": "kiosk"}), timeout=3) as response:
                choice = json.load(response)
            try:
                status = apply(choice, rejected)
            except FileNotFoundError:
                status = "wlr-randr fehlt · siehe Installationsanleitung"
            except (OSError, ValueError, subprocess.SubprocessError):
                status = "HDMI-Abfrage fehlgeschlagen"
        except (OSError, ValueError):
            pass
        time.sleep(4)


if __name__ == "__main__":
    main()
