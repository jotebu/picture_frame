#!/usr/bin/python3 -I
"""Fixed Pi 5 firmware profiles. Linux keeps exclusive control of the fan."""
import os
import re
import sys
import tempfile
from pathlib import Path

CONFIG = Path("/boot/firmware/config.txt")
BEGIN = "# picture_frame fan begin"
END = "# picture_frame fan end"
PROFILES = {"quiet": (55000, 60000, 67500, 75000),
            "standard": (50000, 60000, 67500, 75000),
            "performance": (43000, 52000, 60000, 70000)}


def changed_config(text, mode):
    if mode not in PROFILES:
        raise ValueError("Invalid profile")
    if BEGIN in text or END in text:
        if text.count(BEGIN) != 1 or text.count(END) != 1:
            raise ValueError("Invalid profile markers")
        before, _, tail = text.partition(BEGIN)
        block, end, after = tail.partition(END)
        if not end or block not in (profile_block(k) for k in PROFILES):
            raise ValueError("Unrecognized fan settings")
        text = before + after.removeprefix("\n")
    for line in text.splitlines():
        if re.search(r"\bfan_temp[0-3]|\bcooling_fan\s*=|^dtoverlay=pwm-fan", line.split("#")[0]):
            raise ValueError("Custom fan configuration")
    if mode == "standard":
        return text
    return text.rstrip("\n") + "\n" + BEGIN + profile_block(mode) + END + "\n"


def profile_block(mode):
    temps = PROFILES[mode]
    if not (0 < temps[0] <= 55000 and temps[0] < temps[1] <= 60000
            and temps[1] < temps[2] <= 67500 and temps[2] < temps[3] <= 75000):
        raise ValueError("Unsafe temperature curve")
    lines = ["", "# profile " + mode, "[pi5]"]
    lines += [f"dtparam=fan_temp{i}={value}" for i, value in enumerate(temps)]
    lines += ["dtparam=fan_temp3_speed=255", "[all]", ""]
    return "\n".join(lines)


def main():
    if len(sys.argv) != 2 or not Path("/proc/device-tree/model").read_text().startswith("Raspberry Pi 5"):
        raise SystemExit(1)
    if not CONFIG.is_file() or CONFIG.is_symlink():
        raise SystemExit(1)
    original = CONFIG.read_bytes()
    updated = changed_config(original.decode(), sys.argv[1]).encode()
    if updated == original:
        return
    backup = CONFIG.with_name("config.txt.before-picture-frame-fan")
    if not backup.exists():
        with backup.open("xb") as out:
            out.write(original)
            out.flush()
            os.fsync(out.fileno())
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(updated)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            if CONFIG.read_bytes() != original:
                raise RuntimeError("config.txt changed")
            os.replace(tmp, CONFIG)
            Path("/run/picture-frame-fan-pending").touch()
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
