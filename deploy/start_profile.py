"""Install the early cover and transparent pointer for the kiosk user only."""
import os
from pathlib import Path
import struct
import sys
import tempfile

START = "GDK_BACKEND=wayland python3 /opt/picture-frame/current/deploy/boot-cover.py &"
THEME = "XCURSOR_THEME=picture-frame-blank"
MARK = "# picture_frame 1.6.10"


def write(path, data):
    if path.is_symlink():
        raise ValueError(f"Symlink nicht geändert: {path}")
    if path.is_file() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        if path.exists():
            os.fchmod(tmp.fileno(), path.stat().st_mode & 0o777)
    os.replace(tmp.name, path)


def configure(home, restore=False):
    config = home / ".config/labwc"
    auto = config / "autostart"
    env = config / "environment"
    prefix = MARK + "\n" + START + "\n"
    suffix = "\n" + MARK + "\n" + THEME + "\n"
    inherited = MARK + " inherited\n"
    script = auto.read_text()
    if "frame-kiosk.service" not in script and not restore:
        raise ValueError("Kein Bilderrahmen-Autostart gefunden.")
    if auto.is_symlink() or env.is_symlink():
        raise ValueError("Verknüpfte labwc-Konfiguration bitte manuell prüfen.")
    settings = env.read_text() if env.exists() else ""
    if restore:
        write(auto, script.replace(prefix, "").encode())
        if suffix in settings:
            original = settings.replace(suffix, "")
            if original.startswith(inherited):
                original = original.partition(MARK + " end\n")[2]
            if original:
                write(env, original.encode())
            else:
                env.unlink()
        return

    # A single transparent ARGB pixel in Xcursor format, nominal size 24.
    kind = 0xfffd0002
    data = struct.pack("<16I", 0x72756358, 16, 0x10000, 1, kind, 24, 28,
                       36, kind, 24, 1, 1, 1, 0, 0, 0) + bytes(4)
    icons = home / ".icons/picture-frame-blank/cursors"
    for name in ("left_ptr", "default", "arrow", "top_left_arrow", "pointer", "hand2", "watch", "progress"):
        write(icons / name, data)
    if prefix not in script:
        pos = script.index("\n")+1 if script.startswith("#!") else 0
        write(auto, (script[:pos] + prefix + script[pos:]).encode())
    if suffix not in settings:
        # Preserve distribution settings when creating the first user file.
        if not env.exists() and not list((config / "environment.d").glob("*.env")):
            settings = inherited
            base = Path("/etc/xdg/labwc")
            for source in [base / "environment", *sorted((base / "environment.d").glob("*.env"))]:
                if source.is_file():
                    settings += source.read_text() + "\n"
            settings += MARK + " end\n"
        write(env, (settings + suffix).encode())


if __name__ == "__main__":
    if not os.getuid() or sys.argv[1:] not in ([], ["--restore"]):
        sys.exit("Als Desktop-Benutzer ohne sudo starten. Optional: --restore")
    configure(Path.home(), "--restore" in sys.argv)
    print("Bilderrahmen-Startprofil angepasst. Wirksam ab der nächsten Anmeldung.")
