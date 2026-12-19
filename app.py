"""picture_frame – single-worker LAN service."""
from functools import lru_cache
import sqlite3
from contextlib import closing
import base64
import ipaddress
import hashlib
import unicodedata
import hmac
import json
import os
import re
import secrets
import socket
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
from http.client import HTTPException as HTTPClientError
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("FRAME_DATA", "/var/lib/picture-frame"))
MEDIA = DATA / "bilder"
CONFIG = DATA / "settings.json"
AUTH = DATA / "users.json"
SETUP = DATA / "setup-code"
VERSION = (ROOT / "VERSION").read_text().strip()
TYPES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
VIDEOS = {'.mp4', '.mov', '.m4v', '.3gp'}
CACHE = DATA / 'cache'
VIDEO_MAX = 512 * 1024**2
MAX = 40 * 1024**2
lock = threading.RLock()
sessions = {}
UPDATE_DIR = Path("/run/picture-frame-update")
password_attempts = {}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class Settings(BaseModel):
    resolution: Literal["auto", "hd", "fhd"] = "auto"
    backdrop: Literal["solid", "soft"] = "soft"
    blur: int = 40
    dim: int = 50
    feather: int = 7
    event_name: str = ""
    event_transparency: int = 35
    event_background: str = "#000000"
    event_position: Literal["tl","tc","tr","bl","bc","br"] = "tc"
    announcement_seconds: int = 20
    seconds: int = 10
    rotation: Literal[0, 90, 180, 270] = 0
    fit: Literal["contain", "cover"] = "contain"
    background: str = "#000000"
    shuffle: bool = False
    transition: Literal["fade", "cut", "left", "up", "zoom", "wipe", "random", "black"] = "fade"
    duration: int = 800
    motion: bool = False
    sound: bool = False
    gap: int = 0
    order: list[str] = []


def save(path, data):
    with tempfile.NamedTemporaryFile("w", dir=DATA, delete=False) as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def accounts():
    with lock:
        if not AUTH.exists():
            return {}
        users = json.loads(AUTH.read_text())
        primary = next((rec for rec in users.values() if rec.get("primary")), None)
        if primary is None:
            # Older versions preserve creation order in users.json. Never promote
            # an unknown upload-only account if the original admin was removed.
            primary = next((rec for rec in users.values() if rec["role"] == "admin"), None)
            if primary is not None:
                primary["primary"] = True
                save(AUTH, users)
        elif primary["role"] != "admin":
            primary["role"] = "admin"
            save(AUTH, users)
        return users


def account(data, role):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{1,31}", data.username):
        raise HTTPException(400, "Benutzername mit 2 bis 32 Zeichen, a–z, 0–9, Punkt, Bindestrich oder Unterstrich")
    if not 12 <= len(data.password) <= 100:
        raise HTTPException(400, "Passwort mit 12 bis 100 Zeichen erforderlich")
    salt = secrets.token_hex(16)
    return {"role": role, "salt": salt, "hash": digest(data.password, salt)}


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()


def local_group_access(request: Request):
    # Uvicorn runs with --no-proxy-headers. Only the socket endpoints count.
    if not request.client or not request.scope.get("server"):
        return False
    try:
        peer = ipaddress.IPv4Address(request.client.host)
        local = ipaddress.IPv4Address(request.scope["server"][0])
        if (peer.is_loopback or peer.is_unspecified or peer.is_multicast or peer == local
                or local.is_loopback or str(local) == "192.168.4.1"):
            return False
        host = request.headers.get("host", "").split(":")[0].lower().rstrip(".")
        name = socket.gethostname().lower()
        if host not in (str(local), name, name + ".local"):
            return False
        links = json.loads(subprocess.check_output(
            ["ip", "-j", "-4", "address", "show", "up"], text=True, timeout=2))
        for link in links:
            if link["ifname"] not in ("eth0", "wlan0") or "LOWER_UP" not in link.get("flags", []):
                continue
            for addr in link["addr_info"]:
                if addr.get("local") != str(local) or addr.get("family") != "inet":
                    continue
                network = ipaddress.IPv4Network((str(local), addr["prefixlen"]), strict=False)
                if (network.prefixlen and peer in network and
                        peer not in (network.network_address, network.broadcast_address)):
                    return True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        pass
    return False


def migrate_group_accounts():
    with lock:
        users = accounts()
        changed = False
        for name, rec in users.items():
            if rec["role"] == "group":
                for field in ("salt", "hash", "devices"):
                    if field in rec:
                        del rec[field]
                        changed = True
                revoke_sessions(name)
        if changed:
            save(AUTH, users)


def member(request: Request):
    key = request.headers.get("x-frame", "")
    with lock:
        expires, user, role = sessions.get(key, (0, "", ""))
        if expires <= time.monotonic():
            raise HTTPException(401, "Bitte anmelden")
    if role == "group" and not local_group_access(request):
        raise HTTPException(401, "Gruppenzugang nur im lokalen Netzwerk")
    return {"username": user, "role": role}


def admin(request: Request):
    user = member(request)
    if user["role"] != "admin":
        raise HTTPException(403, "Nur für Administratoren")
    return user


def display(request: Request):
    if request.client.host != "127.0.0.1" or request.headers.get("host") != "127.0.0.1:8080":
        admin(request)


FIXED = {"": "Allgemein", "event": "Event", "notices": "Ankündigungen"}
CORNERS = ("tl", "tr", "bl", "br")


def position(value, main):
    if main and value == main["corner"]:
        return value[0] + ("r" if value[1] == "l" else "l")
    return value


def folders():
    result = {key: {"name": name} for key, name in FIXED.items()}
    for name, rec in accounts().items():
        if rec["role"] == "group":
            result[rec["folder"]] = {"name": name, "group": True, "corner": rec["corner"], "logo": rec.get("logo")}
    return result


def directory(key):
    if not key:
        return MEDIA
    meta = {"name": FIXED[key]} if key in FIXED else folders().get(key)
    if not meta:
        raise HTTPException(404, "Ordner nicht gefunden")
    root = DATA / "ordner"
    path = root / meta["name"]
    if root.is_symlink() or path.is_symlink() or path.parent != root:
        raise HTTPException(403)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def access(user, key):
    if user["role"] in ("admin", "upload"):
        return
    if user["role"] == "group" and key and accounts().get(user["username"], {}).get("folder") == key:
        return
    raise HTTPException(403, "Kein Zugriff auf diesen Ordner")


def target(name, folder="", root=None):
    allowed = set(TYPES) | VIDEOS
    if folder == "notices":
        allowed.add(".pdf")
    if (not name or name.startswith(".") or len(name.encode()) > 240
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or Path(name).suffix.lower() not in allowed):
        raise HTTPException(400, "Ungültiger Dateiname")
    path = (root or directory(folder)) / name
    if path.is_symlink() or path.is_dir():
        raise HTTPException(403, "Verknüpfungen und Verzeichnisse sind gesperrt")
    return path


def stamp(st):
    return f"{st.st_ino}-{st.st_mtime_ns}-{st.st_size}"


def files(folder=""):
    root = directory(folder)
    for p in root.iterdir():
        try:
            path = target(p.name, folder, root)
            st = path.stat()
            video = p.suffix.lower() in VIDEOS
            if path.is_file() and 0 < st.st_size <= (VIDEO_MAX if video else MAX):
                yield p, stamp(st), video
        except (HTTPException, OSError, UnicodeError):
            continue


space_lock = threading.RLock()
conversion = None
MIB = 1024 ** 2


def storage_budget():
    with space_lock:
        disk = shutil.disk_usage(DATA)
        capacity = disk.total * 9 // 10
        free = min(capacity - disk.used, disk.free)
        if conversion:
            path, limit = conversion
            try:
                written = path.stat().st_size
            except FileNotFoundError:
                written = 0
            free -= max(0, limit - written)
        free = max(0, free)
        return dict(total=capacity, used=capacity-free, free=free)


def media_write(out, chunk):
    if not chunk:
        return
    with space_lock:
        if storage_budget()["free"] < len(chunk) + 65536:
            raise HTTPException(507, "Nicht genügend Speicherplatz für diese Datei")
        out.write(chunk)
        out.flush()


def reserve_conversion(work):
    global conversion
    with space_lock:
        free = storage_budget()["free"]
        if free < 8 * MIB:
            return 0
        # The single worker can grow a video only up to the reserved file size.
        limit = min(free - 4 * MIB, 4096 * MIB)
        conversion = (work, limit + 4 * MIB)
        return limit


def convert_loop():
    global conversion
    import logging
    previous = set()
    while True:
        try:
            pending = [(p, key) for folder in folders() for p, key, video in files(folder) if video]
            keep = {key for _, key in pending}
            for item in CACHE.iterdir():
                if item.stem not in keep:
                    item.unlink(missing_ok=True)
            for path, key in pending:
                final = CACHE / (key + ".mp4")
                failed = CACHE / (key + ".error")
                if key not in previous or final.exists() or failed.exists():
                    continue
                work = CACHE / (key + ".tmp")
                work.unlink(missing_ok=True)
                limit = reserve_conversion(work)
                if not limit:
                    continue
                try:
                    subprocess.run([
                        "prlimit", f"--fsize={limit}:{limit}", "--",
                        "nice", "-n", "15", "ffmpeg", "-nostdin", "-v", "error", "-y",
                        "-protocol_whitelist", "file", "-f", "mov", "-threads", "2", "-i", str(path),
                        "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1",
                        "-vf", "fps=30,scale=w='min(iw,if(gte(iw,ih),1920,1080))':"
                        "h='min(ih,if(gte(iw,ih),1080,1920))':force_original_aspect_ratio=decrease:"
                        "force_divisible_by=2,setsar=1,format=yuv420p",
                        "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                        "-crf", "21", "-c:a", "aac", "-ac", "2", "-movflags", "+faststart",
                        "-f", "mp4", str(work)], check=True, timeout=3600)
                    if stamp(path.stat()) == key:
                        subprocess.run(["prlimit", "--fsize=3145728:3145728", "--", "nice", "-n", "15", "ffmpeg", "-v", "error", "-y",
                                        "-i", str(work), "-frames:v", "1", "-vf", "scale=360:-2",
                                        str(CACHE / (key + ".jpg"))], timeout=60)
                        work.replace(final)
                except (subprocess.SubprocessError, OSError):
                    logging.exception("Video conversion failed")
                    failed.touch()
                finally:
                    with space_lock:
                        conversion = None
                        work.unlink(missing_ok=True)
            previous = keep
        except Exception:
            logging.exception("Cache scan failed")
        time.sleep(4)


@app.on_event("startup")
def start():
    migrate_group_accounts()
    CACHE.mkdir(exist_ok=True)
    directory("event")
    directory("notices")
    threading.Thread(target=convert_loop, daemon=True).start()
    if DATA == Path("/var/lib/picture-frame"):
        threading.Thread(target=check_loop, daemon=True).start()


def catalog(manage=False, folder=""):
    with lock:
        cfg = Settings(**json.loads(CONFIG.read_text())) if CONFIG.exists() else Settings()
    found, videos = {}, {}
    for p, key, video in files(folder):
        if video:
            status = ("ready" if (CACHE / (key + ".mp4")).exists()
                      else "error" if (CACHE / (key + ".error")).exists() else "pending")
            videos[p.name] = status
            if not manage and status != "ready":
                continue
        found[p.name] = key
    if folder:
        path = directory(folder) / ".order.json"
        cfg.order = json.loads(path.read_text()) if path.exists() else []
    names = list(dict.fromkeys([n for n in cfg.order if n in found] +
                               sorted(found, key=str.casefold)))
    cfg.order = names
    return dict(settings=cfg.dict(), images=found, videos=videos, version=VERSION, logo=logo_info())


def playlist():
    with lock:
        result = catalog()
        cfg = result["settings"]
        items = result["items"] = {}
        for folder, info in folders().items():
            if not folder:
                continue
            data = catalog(False, folder)
            for name in data["settings"]["order"]:
                revision = data["images"][name]
                meta = dict(folder=folder, name=name, folderName=info["name"])
                if folder == "event":
                    meta.update(text=cfg["event_name"], transparency=cfg["event_transparency"],
                                background=cfg["event_background"],
                                corner=position(cfg["event_position"], result["logo"]))
                elif folder == "notices":
                    meta.update(seconds=cfg["announcement_seconds"])
                elif info.get("logo"):
                    meta.update(logo=info["logo"], corner=position(info["corner"], result["logo"]))
                count = len(list(pages(revision).glob("*.jpg"))) if name.lower().endswith(".pdf") else 1
                for page in range(1, count+1):
                    uid = f"{folder}/{page}/{name}"
                    cfg["order"].append(uid)
                    result["images"][uid] = revision
                    items[uid] = dict(meta, page=page)
                    if name in data["videos"]:
                        result["videos"][uid] = "ready"
        return result


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update({"X-Frame-Version": VERSION, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                             "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                             "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"})
    return response


@app.get("/")
def index():
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__FRAME_VERSION__", VERSION))


@app.get("/show", dependencies=[Depends(display)])
def show():
    return FileResponse(ROOT / "web/show.html")


# Keep these variants on the existing public logo path supported by WSS 1.0.1.
APP_ICONS = {"180": 180, "192": 192, "512": 512, "maskable": 512}


@lru_cache(maxsize=1)
def icon_source():
    # Use the Pi desktop's SVG loader in its own process, outside the web worker.
    render = """
import gi, sys
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
logo = GdkPixbuf.Pixbuf.new_from_file_at_scale(sys.argv[1], 1024, 1024, True)
sys.stdout.buffer.write(logo.save_to_bufferv("png", [], [])[1])
"""
    return subprocess.run(["/usr/bin/python3", "-I", "-c", render, str(ROOT / "web/frame.svg")],
                          check=True, stdout=subprocess.PIPE, timeout=12).stdout


@lru_cache(maxsize=4)
def app_icon(variant):
    from io import BytesIO
    size = APP_ICONS[variant]
    canvas = Image.new("RGB", (size, size), "#d5efff")
    with Image.open(BytesIO(icon_source())) as source:
        art = source.convert("RGBA")
    side = round(size * (0.62 if variant == "maskable" else 0.79))
    art.thumbnail((side, side), Image.Resampling.LANCZOS)
    canvas.paste(art, ((size - art.width) // 2, (size - art.height) // 2), art)
    result = BytesIO()
    canvas.save(result, "PNG")
    return result.getvalue()


@app.get("/assets/{name}")
def assets(name: str, variant: str = ""):
    if name == "frame.svg" and variant:
        if variant == "manifest":
            icons = [{"src": "/assets/frame.svg?variant=" + key, "sizes": f"{size}x{size}",
                      "type": "image/png", "purpose": "maskable" if key == "maskable" else "any"}
                     for key, size in APP_ICONS.items() if key != "180"]
            manifest = dict(id="/", name="Bilderrahmen", short_name="Bilderrahmen", lang="de",
                            start_url="/", scope="/", display="standalone", icons=icons,
                            display_override=["fullscreen", "standalone"],
                            background_color="#101b28", theme_color="#101b28")
            return Response(json.dumps(manifest), media_type="application/manifest+json")
        if variant not in APP_ICONS:
            raise HTTPException(404)
        return Response(app_icon(variant), media_type="image/png")
    if name not in ("admin.js", "show.js", "style.css", "logo.css", "frame.svg", "boot.png"):
        raise HTTPException(404)
    return FileResponse(ROOT / "web" / name)


def update_progress():
    try:
        job, phase = (UPDATE_DIR / "progress").read_text().strip().split()
        return {"job": job, "phase": phase}
    except (OSError, ValueError):
        return {"job": "", "phase": ""}


@app.get("/health")
def health(device: str = ""):
    if device:
        return challenge(device)
    return {"version": VERSION, "ready": MEDIA.is_dir() and (AUTH.is_file() or SETUP.is_file()),
            "update": update_progress()}


class Login(BaseModel):
    public_key: str = ""
    device: str = ""
    signature: str = ""
    password: str
    username: str = ""
    code: str = ""


@app.get("/setup")
def setup(request: Request):
    return {"required": not AUTH.exists(), "groups": AUTH.exists() and local_group_access(request)}


@app.post("/setup")
def initialize(data: Login, request: Request):
    with lock:
        if AUTH.exists() or request.headers.get("x-frame") != "login" or not SETUP.exists():
            raise HTTPException(403, "Einrichtung nicht verfügbar")
        if not hmac.compare_digest(data.code.strip().encode(), SETUP.read_bytes().strip()):
            raise HTTPException(403, "Einrichtungscode falsch")
        save(AUTH, {data.username: dict(account(data, "admin"), primary=True)})
        SETUP.unlink(missing_ok=True)
        return {"ok": True}


# A browser keeps a non-exportable signing key. Only its public part reaches disk here.
challenges = {}
session_devices = {}


def challenge(device):
    if not re.fullmatch("[0-9a-f]{32}", device):
        raise HTTPException(400)
    with lock:
        now = time.monotonic()
        for key in list(challenges):
            if challenges[key][0] <= now:
                challenges.pop(key)
        if len(challenges) >= 512:
            raise HTTPException(429)
        nonce = secrets.token_urlsafe(32)
        challenges[device] = (now + 90, nonce)
        return {"challenge": nonce}


def device_key(raw):
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        data = base64.b64decode(raw, validate=True)
        if len(data) != 65 or data[0] != 4:
            raise ValueError()
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), data)
    except ImportError:
        raise HTTPException(503, "Geräteanmeldung benötigt python3-cryptography")
    except (ValueError, TypeError):
        raise HTTPException(400, "Ungültiger Geräteschlüssel")


def verify_device(auth, data):
    entry = auth.get("devices", {}).get(data.device)
    deadline, nonce = challenges.pop(data.device, (0, ""))
    if not entry or entry["until"] <= time.time() or deadline <= time.monotonic():
        return False
    key = device_key(entry["key"])
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    try:
        raw = base64.b64decode(data.signature, validate=True)
        if len(raw) != 64:
            return False
        signature = utils.encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        key.verify(signature, nonce.encode(), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False


last_failure = 0.0


class SignIn(Login):
    password: str = ""


@app.post("/login")
def login(data: SignIn, request: Request):
    global last_failure
    if request.headers.get("x-frame") != "login":
        raise HTTPException(403)
    with lock:
        now = time.monotonic()
        if now - last_failure < 1:
            raise HTTPException(429, "Bitte kurz warten")
        users = accounts()
        auth = users.get(data.username)
        if auth and auth["role"] == "group":
            if data.device or data.public_key or data.password or not local_group_access(request):
                last_failure = now
                raise HTTPException(401, "Benutzername oder Passwort falsch")
        elif data.device:
            if not auth or not verify_device(auth, data):
                raise HTTPException(401, "Gerät erneut anmelden")
        elif not auth or len(data.password) > 100 or not hmac.compare_digest(
                digest(data.password, auth["salt"]), auth["hash"]):
            last_failure = now
            raise HTTPException(401, "Benutzername oder Passwort falsch")
        for key in list(sessions):
            if sessions[key][0] <= now:
                sessions.pop(key, None)
                session_devices.pop(key, None)
        device = data.device
        if data.public_key and not device:
            device_key(data.public_key)
            devices = auth.setdefault("devices", {})
            for existing in list(devices):
                if devices[existing]["until"] <= time.time():
                    del devices[existing]
            while len(devices) >= 12:
                del devices[next(iter(devices))]
            device = secrets.token_hex(16)
            devices[device] = {"key": data.public_key, "until": time.time() + 30*86400}
            save(AUTH, users)
        token = secrets.token_urlsafe(32)
        lifetime = min(43200, auth["devices"][device]["until"] - time.time()) if device else 43200
        sessions[token] = (now + lifetime, data.username, auth["role"])
        if device:
            session_devices[token] = device
        return {"token": token, "device": device}


@app.get("/me")
def me(user=Depends(member)):
    if user["role"] == "group":
        user["folder"] = accounts().get(user["username"], {}).get("folder")
        if not user["folder"]:
            raise HTTPException(401, "Bitte anmelden")
    return dict(user, storage=storage_budget(), hostname=socket.gethostname(), version=VERSION)


class NewUser(BaseModel):
    username: str
    password: str
    role: Literal["admin", "upload"] = "upload"


class RoleChange(BaseModel):
    role: Literal["admin", "upload"]


def revoke_sessions(name):
    for key, session in list(sessions.items()):
        if session[1] == name:
            sessions.pop(key, None)
            session_devices.pop(key, None)


def check_account_change(users, name):
    if name not in users:
        raise HTTPException(404, "Konto nicht gefunden")
    if users[name]["role"] == "group":
        raise HTTPException(409, "Bitte unter Gruppen verwalten")
    if users[name].get("primary"):
        raise HTTPException(409, "Das Hauptkonto ist geschützt")
    if users[name]["role"] == "admin" and sum(u["role"] == "admin" for u in users.values()) <= 1:
        raise HTTPException(409, "Mindestens ein Admin muss erhalten bleiben")


@app.post("/users", dependencies=[Depends(admin)])
def add_user(data: NewUser, request: Request):
    with lock:
        admin(request)
        users = accounts()
        if any(data.username.casefold() == key.casefold() for key in users):
            raise HTTPException(409, "Benutzer existiert bereits")
        users[data.username] = account(data, data.role)
        save(AUTH, users)


@app.patch("/users/{name}", dependencies=[Depends(admin)])
def change_role(name: str, data: RoleChange, request: Request):
    with lock:
        admin(request)
        users = accounts()
        check_account_change(users, name)
        if users[name]["role"] == data.role:
            return {"changed": False}
        users[name].pop("devices", None)
        users[name]["role"] = data.role
        save(AUTH, users)
        revoke_sessions(name)
        return {"changed": True}


@app.delete("/users/{name}", dependencies=[Depends(admin)])
def remove_user(name: str, request: Request):
    with lock:
        current = admin(request)
        users = accounts()
        check_account_change(users, name)
        if current["username"] == name:
            raise HTTPException(409, "Das eigene Konto kann nicht gelöscht werden")
        del users[name]
        save(AUTH, users)
        revoke_sessions(name)


@app.post("/logout", dependencies=[Depends(member)])
def logout(request: Request):
    with lock:
        token = request.headers["x-frame"]
        device = session_devices.get(token)
        name = member(request)["username"]
        if device:
            users = accounts()
            users[name].get("devices", {}).pop(device, None)
            save(AUTH, users)
            for key, bound in list(session_devices.items()):
                if bound == device:
                    sessions.pop(key, None)
                    session_devices.pop(key, None)
        sessions.pop(token, None)


last_player_poll = 0.0


@app.get("/boot-status", dependencies=[Depends(display)])
def boot_status():
    return last_player_poll


@app.get("/state", dependencies=[Depends(display)])
def state(request: Request):
    global last_player_poll
    if request.client.host == "127.0.0.1":
        last_player_poll = time.monotonic()
    return playlist()


def sensor_value(path):
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def fan_rpm():
    for path in Path("/sys/class/hwmon").glob("hwmon*/fan1_input"):
        try:
            if (path.parent / "name").read_text().strip() in ("pwmfan", "pwm_fan", "pwm-fan"):
                return sensor_value(path)
        except OSError:
            continue
    return None


hdmi_status = (0, "")


@app.post("/hdmi")
def hdmi(request: Request, status: str = ""):
    global hdmi_status
    if (request.client.host != "127.0.0.1" or request.headers.get("host") != "127.0.0.1:8080"
            or request.headers.get("x-frame") != "kiosk" or len(status) > 180):
        raise HTTPException(403)
    hdmi_status = (time.monotonic(), status)
    with lock:
        return Settings(**json.loads(CONFIG.read_text())).resolution if CONFIG.exists() else "auto"


REMOTE_RUNTIME = Path("/run/frame-remote")
REMOTE_HOST = Path("/etc/picture-frame-remote.host")


def remote_config():
    path = DATA / "remote.json"
    if not path.exists():
        return {"enabled": False, "key": "", "revision": ""}
    return json.loads(path.read_text())


def remote_status(request):
    with lock:
        cfg = remote_config()
    try:
        host = REMOTE_HOST.read_text().strip()
    except OSError:
        host = ""
    state = "disabled" if not cfg["enabled"] else "starting"
    if not host:
        state = "missing"
    else:
        try:
            live = json.loads((REMOTE_RUNTIME / "status").read_text())
            if not 0 <= time.monotonic() - live["time"] < 15:
                state = "stopped"
            elif live["revision"] == cfg["revision"] and cfg["enabled"]:
                state = live["state"]
        except (OSError, ValueError, KeyError, TypeError):
            state = "stopped"
    return dict(enabled=cfg["enabled"], configured=bool(cfg["key"]), host=host, state=state,
                editable=bool(host) and request.headers.get("host", "").split(":")[0].lower() not in (host, "frame-remote.invalid"))


class RemoteSettings(BaseModel):
    enabled: bool
    key: str = ""


@app.put("/remote", dependencies=[Depends(admin)])
def set_remote(data: RemoteSettings, request: Request):
    with lock:
        admin(request)
        status = remote_status(request)
        if not status["editable"]:
            raise HTTPException(403, "Fernzugriff nur am lokalen Gerät einrichten.")
        key = data.key.strip()
        if key and not re.fullmatch("[0-9a-f]{64}", key):
            raise HTTPException(400, "Ungültiger Geräteschlüssel. Bitte alle 64 Zeichen einfügen.")
        cfg = remote_config()
        if data.enabled and not (key or cfg["key"]):
            raise HTTPException(400, "Bitte zuerst den Geräteschlüssel eintragen.")
        if data.enabled and status["state"] == "stopped":
            raise HTTPException(503, "Der Fernzugriffsdienst läuft nicht.")
        if key or cfg["enabled"] != data.enabled:
            save(DATA / "remote.json", dict(enabled=data.enabled, key=key or cfg["key"],
                                            revision=secrets.token_hex(12)))
        return remote_status(request)


# Only the local TV player writes the journal. Keep it separate from /state,
# which is also polled by clients and is not evidence of a displayed frame.
class PlaybackEntry(BaseModel):
    session: str
    run: int
    seq: int
    at: int
    elapsed: int
    kind: Literal["show", "skip", "end"]
    item: str = ""
    mode: str = ""
    plan: list[tuple[str, str, str, int, int]] | None = None
    failed: bool = False


def journal():
    db = sqlite3.connect(DATA / "playback.sqlite3", timeout=3)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("""CREATE TABLE IF NOT EXISTS rounds(
        id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, run INTEGER,
        started INTEGER, mode TEXT, plan TEXT, status TEXT, UNIQUE(session,run))""")
    db.execute("""CREATE TABLE IF NOT EXISTS plays(
        round_id INTEGER REFERENCES rounds(id) ON DELETE CASCADE,
        seq INTEGER, item TEXT, at INTEGER, elapsed INTEGER, duration INTEGER,
        kind TEXT, PRIMARY KEY(round_id,seq))""")
    return db


@app.post("/play-log")
def log_play(request: Request, entry: PlaybackEntry):
    if (request.client.host != "127.0.0.1" or request.headers.get("host") != "127.0.0.1:8080"
            or request.headers.get("x-frame") != "kiosk"):
        raise HTTPException(403)
    with closing(journal()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id,status FROM rounds WHERE session=? AND run=?",
                         (entry.session, entry.run)).fetchone()
        if row and (row["status"] != "live" or db.execute(
                "SELECT 1 FROM plays WHERE round_id=? AND seq=?", (row["id"], entry.seq)).fetchone()):
            return True
        if not row:
            if not entry.plan or entry.kind == "end":
                raise HTTPException(409)
            db.execute("UPDATE rounds SET status='interrupted' WHERE status='live' AND session<>?",
                       (entry.session,))
            rid = db.execute("""INSERT INTO rounds(session,run,started,mode,plan,status)
                VALUES(?,?,?,?,?,'live')""", (entry.session, entry.run, entry.at, entry.mode,
                                             json.dumps(entry.plan, ensure_ascii=False))).lastrowid
            db.execute("DELETE FROM rounds WHERE id NOT IN (SELECT id FROM rounds ORDER BY id DESC LIMIT 3)")
        else:
            rid = row["id"]
        if entry.kind != "skip":
            db.execute("""UPDATE plays SET duration=max(0,?-elapsed), kind=?
                WHERE duration IS NULL AND round_id IN
                (SELECT id FROM rounds WHERE session=?)""",
                       (entry.elapsed, "failed" if entry.failed else "show", entry.session))
        db.execute("UPDATE rounds SET status='done' WHERE status='live' AND session=? AND id<>?",
                   (entry.session, rid))
        if entry.kind == "end":
            db.execute("UPDATE rounds SET status='interrupted' WHERE id=?", (rid,))
        else:
            db.execute("INSERT INTO plays VALUES(?,?,?,?,?,?,?)",
                       (rid, entry.seq, entry.item, entry.at, entry.elapsed,
                        0 if entry.kind == "skip" else None, entry.kind))
    return True


def playback_history():
    with closing(journal()) as db:
        db.execute("BEGIN")
        result = []
        for row in db.execute("SELECT id,started,status,mode,plan FROM rounds ORDER BY id DESC"):
            events = db.execute("SELECT item,at,duration,kind FROM plays WHERE round_id=? ORDER BY seq",
                                (row["id"],))
            result.append(dict(id=row["id"], started=row["started"], status=row["status"],
                               mode=row["mode"], plan=json.loads(row["plan"]),
                               events=[dict(event) for event in events]))
        return result


@app.get("/manage")
def manage(request: Request, folder: str = "", user=Depends(member), history: bool = False):
    if history:
        if user["role"] != "admin":
            raise HTTPException(403)
        return playback_history()
    with lock:
        access(user, folder)
        listing = catalog(True, folder)
        if user["role"] == "group":
            return dict(settings={"order": listing["settings"]["order"]}, images=listing["images"],
                        videos=listing["videos"], folder=folder,
                        groupLogo=accounts()[user["username"]].get("logo"))
        available = folders()
        if user["role"] == "upload":
            # The existing role ID is retained for accounts and remembered devices.
            return dict(settings={"order": listing["settings"]["order"]}, images=listing["images"],
                        videos=listing["videos"], folder=folder,
                        folders={key: {"name": info["name"]} for key, info in available.items()})
        for meta in available.values():
            if "corner" in meta:
                meta["corner"] = position(meta["corner"], listing["logo"])
        cfg = listing["settings"]
        cfg["event_position"] = position(cfg["event_position"], listing["logo"])
    status = UPDATE_DIR / "status"
    temp = sensor_value(Path("/sys/class/thermal/thermal_zone0/temp"))
    return dict(**listing, folder=folder, folders=available, remote=remote_status(request),
                hdmi=hdmi_status[1] if time.monotonic()-hdmi_status[0] < 20 else "",
                release=release_info, logo_slots=[slot for slot in ("fixed", "custom")
                                              if logo_path(slot).is_file()], rpm=fan_rpm(), temperature=round(temp / 1000, 1) if temp is not None else None,
                users=[{"username": name, "role": info["role"]} for name, info in accounts().items()
                       if not info.get("primary") and info["role"] != "group"],
                hostname=socket.gethostname(),
                update=status.read_text().strip() if status.exists() else "")


@app.get("/preview/{name}")
def preview(name: str, large: bool = False, folder: str = "", user=Depends(member)):
    access(user, folder)
    from io import BytesIO
    from fastapi.responses import Response
    p = target(name, folder)
    if not p.is_file():
        raise HTTPException(404)
    if p.suffix.lower() == ".pdf":
        p = pdf_file(p, 1)
    if p.suffix.lower() in VIDEOS:
        jpg = CACHE / (stamp(p.stat()) + ".jpg")
        if not jpg.exists():
            raise HTTPException(404)
        return FileResponse(jpg)
    try:
        with Image.open(p, formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > photo_limit(im.format):
                raise ValueError()
            im.thumbnail((1440, 1440) if large else (480, 360))
            buf = BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(buf, "JPEG")
            return Response(buf.getvalue(), media_type="image/jpeg")
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422)


@app.get("/image/{name}", dependencies=[Depends(display)])
def image(name: str, folder: str = "", page: int = 1):
    p = target(name, folder)
    if p.suffix.lower() == ".pdf":
        return pdf_page(p, page)
    if p.suffix.lower() in VIDEOS and p.is_file():
        video = CACHE / (stamp(p.stat()) + ".mp4")
        if video.is_file():
            return FileResponse(video, media_type="video/mp4")
        raise HTTPException(404)
    if not p.is_file() or p.stat().st_size > MAX:
        raise HTTPException(404)
    return FileResponse(p, media_type="image/" + TYPES[p.suffix.lower()].lower())


@app.put("/image/{name}")
async def upload(name: str, request: Request, folder: str = "", user=Depends(member)):
    access(user, folder)
    path = target(name, folder)
    pdf = path.suffix.lower() == ".pdf"
    prepared = None
    video = path.suffix.lower() in VIDEOS
    with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as f:
        tmp = Path(f.name)
        try:
            async for chunk in request.stream():
                if f.tell() + len(chunk) > (VIDEO_MAX if video else MAX):
                    raise HTTPException(413, "Maximal 40 MiB pro Bild und 512 MiB pro Video")
                media_write(f, chunk)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            from starlette.concurrency import run_in_threadpool
            if pdf:
                prepared = await run_in_threadpool(render_pdf, tmp)
            elif video:
                if not tmp.stat().st_size:
                    raise HTTPException(400, "Leere Datei")
                await run_in_threadpool(validate_video, tmp)
            else:
                await run_in_threadpool(validate, tmp, path)
            tmp.chmod(0o660)
            with lock:
                access(member(request), folder)
                if path != target(name, folder):
                    raise HTTPException(409, "Ordner geändert")
                if user["role"] in ("admin", "upload"):
                    old_pages = pages(stamp(path.stat())) if pdf and path.is_file() else None
                    os.replace(tmp, path)
                    prepared = None
                    if old_pages:
                        shutil.rmtree(old_pages, ignore_errors=True)
                else:
                    try:
                        os.link(tmp, path)
                    except FileExistsError:
                        raise HTTPException(409, "Datei vorhanden. Bitte anders benennen.")
        finally:
            tmp.unlink(missing_ok=True)
            if prepared:
                shutil.rmtree(prepared, ignore_errors=True)
    return {"saved": name}


def pages(key):
    return DATA / "pdf-seiten" / key


def pdf_page(path, page):
    return FileResponse(pdf_file(path, page), media_type="image/jpeg")


def pdf_file(path, page):
    if not path.is_file() or not 1 <= page <= 50:
        raise HTTPException(404)
    file = pages(stamp(path.stat())) / f"{page}.jpg"
    if not file.is_file():
        raise HTTPException(404)
    return file


pdf_worker = threading.Lock()


def render_pdf(path):
    if not shutil.which("pdftoppm") or not shutil.which("pdfinfo"):
        raise HTTPException(503, "PDF-Unterstützung auf dem Pi installieren: sudo apt install poppler-utils")
    with path.open("rb") as source:
        if not source.read(5) == b"%PDF-":
            raise HTTPException(400, "Keine PDF-Datei")
    if not pdf_worker.acquire(blocking=False):
        raise HTTPException(409, "Ein PDF wird gerade verarbeitet")
    dest = pages(stamp(path.stat()))
    try:
        # Fixed commands, no shell, restricted address space, CPU, files and runtime.
        prefix = ["prlimit", "--as=805306368", "--cpu=25", "--fsize=12582912", "--",
                  "nice", "-n", "15"]
        opts = dict(check=True, timeout=30, stderr=subprocess.DEVNULL, env={"LC_ALL":"C","PATH":"/usr/bin:/bin"})
        with tempfile.TemporaryDirectory(dir=DATA) as work:
            temp = Path(work)
            with (temp / "info").open("wb") as out:
                subprocess.run(prefix + ["pdfinfo", str(path)], stdout=out, **opts)
            info = (temp / "info").read_bytes()
            match = re.search(rb"^Pages:\s+(\d+)", info, re.M)
            if not match or not 1 <= int(match[1]) <= 50 or re.search(rb"^Encrypted:\s+yes", info, re.M):
                raise HTTPException(400, "Nur ungeschützte PDFs mit 1 bis 50 Seiten")
            (temp / "info").unlink()
            started = time.monotonic()
            for page in range(1, int(match[1])+1):
                if time.monotonic() - started > 95:
                    raise HTTPException(400, "PDF zu aufwendig. Bitte verkleinern.")
                rendered = subprocess.run(prefix + ["pdftoppm", "-jpeg", "-scale-to", "2048",
                                          "-f", str(page), "-l", str(page), "-singlefile", str(path)],
                                          stdout=subprocess.PIPE, **opts)
                with (temp / f"{page}.jpg").open("wb") as out:
                    media_write(out, rendered.stdout)
                with Image.open(out.name, formats=["JPEG"]) as image:
                    image.verify()
            dest.parent.mkdir(exist_ok=True)
            temp.rename(dest)
        return dest
    except (OSError, ValueError, subprocess.SubprocessError):
        raise HTTPException(400, "PDF konnte nicht gelesen werden")
    finally:
        pdf_worker.release()


def validate_video(tmp):
    try:
        result = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                                 "-f", "mov", "-select_streams", "V:0", "-show_entries",
                                 "stream=width,height", "-of", "json", str(tmp)],
                                check=True, capture_output=True, timeout=20)
        info = json.loads(result.stdout)["streams"][0]
        if not 0 < info["width"] * info["height"] <= 33554432:
            raise ValueError()
    except (subprocess.SubprocessError, ValueError, IndexError, KeyError):
        raise HTTPException(400, "Kein lesbares Handyvideo oder Auflösung zu hoch")


def photo_limit(fmt):
    return 64_000_000 if fmt in ("JPEG", "MPO") else 32_000_000


def validate(tmp, path):
    if not tmp.stat().st_size:
        raise HTTPException(400, "Die Bilddatei ist leer.")
    try:
        with Image.open(tmp, formats=["PNG", "JPEG", "WEBP"]) as im:
            # Pillow can identify a phone JPEG with auxiliary frames as MPO.
            fmt = "JPEG" if im.format == "MPO" else im.format
            expected = TYPES[path.suffix.lower()]
            if fmt != expected:
                raise HTTPException(400, f"Datei enthält {fmt} statt {expected}. Bitte die Dateiendung prüfen.")
            limit = photo_limit(fmt)
            if im.width * im.height > limit:
                raise HTTPException(400, f"{im.width} × {im.height} Pixel – maximal {limit // 1_000_000} Megapixel für {fmt}.")
            if fmt == "JPEG" and im.width * im.height > 32_000_000:
                # Decode at reduced resolution for validation only. Keep original bytes and EXIF.
                im.draft("RGB", (max(1, im.width // 2), max(1, im.height // 2)))
            im.load()
    except Image.DecompressionBombError:
        raise HTTPException(400, "Bildauflösung zu hoch. Bitte das Foto verkleinern.")
    except UnidentifiedImageError:
        with tmp.open("rb") as source:
            header = source.read(32)
        if header[4:8] == b"ftyp":
            raise HTTPException(400, "Kein JPEG, PNG oder WebP. Bitte das Foto als JPEG exportieren statt es umzubenennen.")
        raise HTTPException(400, "Bildformat nicht lesbar. Bitte als JPEG, PNG oder WebP neu exportieren.")
    except (OSError, ValueError, SyntaxError, EOFError):
        raise HTTPException(400, "Bilddaten unvollständig oder beschädigt. Bitte die Originaldatei erneut exportieren.")


@app.delete("/image/{name}")
def delete(name: str, folder: str = "", user=Depends(member), revision: str = ""):
    with lock:
        access(user, folder)
        path = target(name, folder)
        if revision and (not path.is_file() or stamp(path.stat()) != revision):
            raise HTTPException(409, "Datei wurde inzwischen geändert. Auswahl prüfen.")
        old = pages(stamp(path.stat())) if path.suffix.lower() == ".pdf" and path.is_file() else None
        path.unlink(missing_ok=True)
        if old:
            shutil.rmtree(old, ignore_errors=True)


def settings_access(folder: str = "", section: str = "", user=Depends(member)):
    if user["role"] == "admin":
        return
    if user["role"] == "upload" and folder == "event" and section == "order":
        return
    raise HTTPException(403, "Nur für Administratoren")


@app.put("/settings", dependencies=[Depends(settings_access)])
def settings(data: Settings, folder: str = "", section: str = ""):
    if folder:
        with lock:
            directory(folder)
            if folder == "event" and section == "order":
                current_names = catalog(True, folder)["images"]
                if len(data.order) != len(current_names) or set(data.order) != set(current_names):
                    raise HTTPException(409, "Event wurde geändert. Bitte aktualisieren.")
            for name in data.order:
                target(name, folder)
            save(directory(folder) / ".order.json", data.order)
        return
    if not re.fullmatch("#[0-9a-fA-F]{6}", data.event_background):
        raise HTTPException(400, "Ungültige Event-Hintergrundfarbe")
    if not 0 <= data.event_transparency <= 100:
        raise HTTPException(400, "Transparenz muss zwischen 0 und 100 % liegen")
    if not 1 <= data.announcement_seconds <= 86400 or len(data.event_name) > 80:
        raise HTTPException(400, "Titel bis 80 Zeichen, Dauer 1 bis 86400 Sekunden")
    if section == "program":
        with lock:
            if position(data.event_position, logo_info()) != data.event_position:
                raise HTTPException(409, "Diese Ecke ist für das Hauptlogo belegt")
            current = Settings(**json.loads(CONFIG.read_text())) if CONFIG.exists() else Settings()
            current.event_name = data.event_name.strip()
            current.event_position = data.event_position
            current.event_transparency = data.event_transparency
            current.event_background = data.event_background
            current.announcement_seconds = data.announcement_seconds
            save(CONFIG, current.dict())
        return
    if not (0 <= data.blur <= 100 and 0 <= data.dim <= 100 and 0 <= data.feather <= 25):
        raise HTTPException(400, "Ungültige Hintergrundwerte")
    if not 0 <= data.duration <= 5000 or not 0 <= data.gap <= 60:
        raise HTTPException(400, "Ungültige Übergangs- oder Pausendauer")
    if not 1 <= data.seconds <= 86400 or not re.fullmatch("#[0-9a-fA-F]{6}", data.background):
        raise HTTPException(400, "Ungültige Dauer oder Farbe")
    for name in data.order:
        target(name)
    with lock:
        if section == "display_fields":
            # Merge only edited controls so concurrent admins and event ordering are independent.
            changes = data.dict(exclude_unset=True, exclude={"order"})
            if "event_position" in changes and position(data.event_position, logo_info()) != data.event_position:
                raise HTTPException(409, "Diese Ecke ist für das Hauptlogo belegt")
            if "event_name" in changes:
                changes["event_name"] = data.event_name.strip()
            current = Settings(**json.loads(CONFIG.read_text())) if CONFIG.exists() else Settings()
            if changes:
                save(CONFIG, {**current.dict(), **changes})
            return changes
        if section in ("display", "display_all", "order"):
            current = Settings(**json.loads(CONFIG.read_text())) if CONFIG.exists() else Settings()
            if section == "display_all":
                if position(data.event_position, logo_info()) != data.event_position:
                    raise HTTPException(409, "Diese Ecke ist für das Hauptlogo belegt")
                data.event_name = data.event_name.strip()
                data.order = current.order
            elif section == "display":
                data.order = current.order
                for key in ("event_name", "event_position", "event_transparency", "event_background", "announcement_seconds"):
                    setattr(data, key, getattr(current, key))
            else:
                current.order = data.order
                data = current
        save(CONFIG, data.dict())


class PasswordChange(BaseModel):
    current: str
    password: str
    repeat: str


@app.post("/me/password", dependencies=[Depends(member)])
def change_password(data: PasswordChange, request: Request):
    with lock:
        username = member(request)["username"]
        users = accounts()
        record = users[username]
        if record["role"] == "group":
            raise HTTPException(403, "Gruppen verwenden kein Passwort")
        now = time.monotonic()
        if now < password_attempts.get(username, 0):
            raise HTTPException(429, "Bitte kurz warten und erneut versuchen")
        if len(data.current) > 100 or not hmac.compare_digest(
                digest(data.current, record["salt"]), record["hash"]):
            password_attempts[username] = now + 2
            raise HTTPException(400, "Aktuelles Passwort ist falsch")
        if data.password != data.repeat:
            raise HTTPException(400, "Die neuen Passwörter stimmen nicht überein")
        if data.password == data.current:
            raise HTTPException(400, "Bitte ein anderes Passwort wählen")
        credentials = Login(username=username, password=data.password)
        record.pop("devices", None)
        record.update(account(credentials, record["role"]))
        save(AUTH, users)
        revoke_sessions(username)
        password_attempts.pop(username, None)
        return {"ok": True}


@app.post("/system/{action}", dependencies=[Depends(admin)])
def system(action: str, data: Login, request: Request):
    if action not in ("hostname", "update", "reboot"):
        raise HTTPException(404)
    value = data.password if action == "hostname" else ""
    if action == "hostname" and not re.fullmatch(r"[a-z][a-z0-9-]{0,13}[a-z0-9]", value):
        raise HTTPException(400, "Hostname mit 2 bis 15 Zeichen erforderlich")
    if action == "update":
        result = check_version()
        if result["newer"] is None:
            raise HTTPException(503, "Git-Stand oder Versionsnummer konnte nicht geprüft werden. Bitte erneut versuchen.")
        if not result["newer"]:
            return {"ok": True, "current": True, "version": VERSION}
    with lock:
        admin(request)
        before = update_progress()["job"] if action == "update" else None
        try:
            subprocess.run(["sudo", "-n", "/usr/local/sbin/frame-control", action],
                           input=value, text=True, timeout=25, check=True)
        except subprocess.SubprocessError:
            raise HTTPException(503, "Systemaktion fehlgeschlagen")
    return {"ok": True, "previous_job": before}


class WifiRequest(BaseModel):
    ssid: str = ""
    password: str = ""
    hidden: bool = False


def wifi_call(payload):
    try:
        with socket.socket(socket.AF_UNIX) as channel:
            channel.settimeout(6)
            channel.connect("/run/frame-wifi/control")
            channel.sendall(json.dumps(payload).encode() + b"\n")
            result = json.loads(channel.makefile("rb").readline(262144))
    except (OSError, ValueError):
        raise HTTPException(503, "WLAN-Dienst beschäftigt oder nicht installiert. Nach Erstupgrade install.sh ausführen.")
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@app.get("/wifi", dependencies=[Depends(admin)])
def wifi_status():
    status = wifi_call({"action": "status"})
    status.pop("saved", None)  # Older system service during an upgrade.
    return status


@app.post("/wifi/{action}", dependencies=[Depends(admin)])
def wifi_action(action: Literal["scan", "connect", "hotspot"], data: WifiRequest):
    return wifi_call(dict(action=action, **data.dict()))


Corner = Literal["tl", "tr", "bl", "br"]


LogoSlot = Literal["fixed", "custom"]
LogoStyle = Literal["soft", "corner", "plain"]


def logo_path(slot):
    return DATA / ("fixed-logo.png" if slot == "fixed" else "logo.png")


def logo_config():
    cfg = DATA / "logo.json"
    if cfg.exists():
        saved = json.loads(cfg.read_text())
        if isinstance(saved, dict):
            return saved
        # Version 0.3.1 stored only the corner. Preserve the existing appearance.
        return {"slot": "custom", "corner": saved, "style": "plain"}
    return {"slot": "custom", "corner": "tr", "style": "soft"}


def logo_info():
    with lock:
        options = logo_config()
        slot = options["slot"]
        try:
            revision = stamp(logo_path(slot).stat())
        except FileNotFoundError:
            return None
        return dict(options, revision=slot + "-" + revision)


@app.get("/me/logo")
def own_logo(user=Depends(member)):
    with lock:
        if user["role"] != "group":
            raise HTTPException(403, "Nur für Gruppen")
        folder = accounts().get(user["username"], {}).get("folder")
        access(user, folder)
        return read_logo(folder=folder)


@app.get("/logo", dependencies=[Depends(display)])
def read_logo(slot: LogoSlot | None = None, folder: str = ""):
    with lock:
        if folder:
            if folder in FIXED:
                raise HTTPException(404)
            meta = folders().get(folder)
            if not meta or not meta.get("logo"):
                raise HTTPException(404)
            return FileResponse(directory(folder) / (".logo-" + meta["logo"] + ".png"), media_type="image/png")
        path = logo_path(slot or logo_config()["slot"])
        if not path.is_file():
            raise HTTPException(404, "Kein Logo hochgeladen")
        return FileResponse(path, media_type="image/png")


def prepare_logo(payload):
    from io import BytesIO
    try:
        with Image.open(BytesIO(payload), formats=["PNG", "JPEG", "WEBP"]) as img:
            if img.width * img.height > 12000000:
                raise ValueError()
            img.thumbnail((1600, 1000))
            return ImageOps.exif_transpose(img).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(400, "Ungültiges Logo oder mehr als 12 Megapixel")


def edit_group(request, folder, corner, payload):
    from io import BytesIO
    try:
        head, sep, logo = payload.partition(b"\n")
        if not sep or len(head) > 2048:
            raise ValueError()
        data = json.loads(head)
        name = unicodedata.normalize("NFC", data["name"].strip())
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(400, "Gruppendaten ungültig")
    if (not re.fullmatch(r"[^\W_][\w .-]{0,39}", name) or name.endswith(".")
            or name.casefold() in {v.casefold() for v in FIXED.values()}):
        raise HTTPException(400, "Gruppenname mit 1 bis 40 Zeichen, Buchstaben oder Zahlen am Anfang")
    encoded = BytesIO()
    if logo:
        prepare_logo(logo).save(encoded, "PNG")
    with lock:
        admin(request)
        users = accounts()
        groups = {r["folder"]: n for n,r in users.items() if r["role"] == "group"}
        new = folder == "new"
        if new and len(groups) >= 6:
            raise HTTPException(409, "Maximal sechs Gruppen")
        if not new and folder not in groups:
            raise HTTPException(404, "Gruppe nicht gefunden")
        old = groups.get(folder)
        if any(n != old and n.casefold() == name.casefold() for n in users):
            raise HTTPException(409, "Name bereits vergeben")
        if new:
            folder = secrets.token_hex(12)
        record = {"role": "group"} if new else dict(users[old])
        remove_logo = data.get("removeLogo") is True
        if remove_logo and logo:
            raise HTTPException(400, "Logo entweder ersetzen oder entfernen")
        if (logo or (record.get("logo") and not remove_logo)) and position(corner, logo_info()) != corner:
            raise HTTPException(409, "Diese Ecke ist für das Hauptlogo belegt")
        root = DATA / "ordner"
        if root.is_symlink():
            raise HTTPException(403)
        root.mkdir(exist_ok=True)
        dest = root / name
        before = None if new else directory(folder)
        if name != old and (dest.exists() or dest.is_symlink()):
            raise HTTPException(409, "Ordner bereits vorhanden")
        if new:
            dest.mkdir(mode=0o700)
        elif name != old:
            before.rename(dest)
        old_logo = record.get("logo")
        if remove_logo:
            record.pop("logo", None)
        asset = None
        try:
            if logo:
                record["logo"] = secrets.token_hex(12)
                asset = dest / (".logo-" + record["logo"] + ".png")
                with asset.open("xb") as out:
                    media_write(out, encoded.getbuffer())
            if old:
                del users[old]
            users[name] = dict(record, folder=folder, corner=corner)
            save(AUTH, users)
        except Exception:
            if asset:
                asset.unlink(missing_ok=True)
            if new:
                dest.rmdir()
            elif name != old:
                dest.rename(before)
            raise
        if old and name != old:
            revoke_sessions(old)
        if (logo or remove_logo) and old_logo:
            (dest / (".logo-" + old_logo + ".png")).unlink(missing_ok=True)
        return {"folder":folder}


def archive_group(request, folder):
    with lock:
        admin(request)
        users = accounts()
        name = next((n for n,r in users.items() if r.get("folder") == folder and r["role"] == "group"), None)
        if not name:
            raise HTTPException(404)
        path = directory(folder)
        archive = DATA / "archiv"
        archive.mkdir(mode=0o700, exist_ok=True)
        dest = archive / (name + "-" + folder)
        path.rename(dest)
        try:
            del users[name]
            save(AUTH, users)
        except Exception:
            dest.rename(path)
            raise
        revoke_sessions(name)
        return {"ok":True}


@app.put("/logo", dependencies=[Depends(admin)])
async def store_logo(request: Request, corner: Corner, slot: LogoSlot | None = None,
                     style: LogoStyle | None = None, folder: str = ""):
    from starlette.concurrency import run_in_threadpool
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > 8 * 1024**2:
            raise HTTPException(413, "Logo darf maximal 8 MiB groß sein")
        payload.extend(chunk)
    if folder:
        return await run_in_threadpool(edit_group, request, folder, corner, bytes(payload))
    with lock:
        previous = logo_config()
        options = {"slot": slot or previous["slot"], "style": style or previous["style"],
                   "corner": corner}
        path = logo_path(options["slot"])
    if payload:
        image = await run_in_threadpool(prepare_logo, payload)
        with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as out:
            tmp = Path(out.name)
            try:
                from io import BytesIO
                encoded = BytesIO()
                await run_in_threadpool(image.save, encoded, "PNG")
                media_write(out, encoded.getbuffer())
                out.flush()
                os.fsync(out.fileno())
                out.close()
                with lock:
                    os.replace(tmp, path)
                    save(DATA / "logo.json", options)
            finally:
                tmp.unlink(missing_ok=True)
    else:
        with lock:
            if not path.exists():
                raise HTTPException(400, "Zuerst ein Logo auswählen")
            save(DATA / "logo.json", options)
    return logo_info()


@app.delete("/logo", dependencies=[Depends(admin)])
def delete_logo(request: Request, slot: LogoSlot | None = None, folder: str = ""):
    if folder:
        return archive_group(request, folder)
    with lock:
        selected = slot or logo_config()["slot"]
        logo_path(selected).unlink(missing_ok=True)
        # Keep the selection so a previously inactive logo cannot appear unexpectedly.


release_info = {"checked": None, "newer": None, "latest": None}
check_lock = threading.Lock()
cpu_lock = threading.Lock()
cpu_previous = None


def version_number(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("Invalid version")
    return tuple(map(int, value.split(".")))


def remote_version():
    # Resolve the branch through the same Git remote used by update.sh.
    # A cached VERSION from another commit cannot satisfy this request.
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--exit-code", "https://github.com/jotebu/picture_frame.git",
             "refs/heads/main"], cwd="/", env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            capture_output=True, text=True, timeout=12, check=True)
        sha, ref = result.stdout.split()
        if ref != "refs/heads/main" or not re.fullmatch(r"[a-f0-9]{40}", sha):
            return None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    urls = (
        f"https://raw.githubusercontent.com/jotebu/picture_frame/{sha}/VERSION",
        f"https://api.github.com/repos/jotebu/picture_frame/contents/VERSION?ref={sha}",
    )
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={
                "Cache-Control": "no-cache, no-store", "Accept": "application/vnd.github.raw+json",
                "User-Agent": "picture-frame/" + VERSION,
            })
            with urllib.request.urlopen(req, timeout=7) as response:
                latest = response.read(65).decode("ascii").strip()
            if version_number(latest) >= version_number(VERSION):
                return latest
        except (OSError, ValueError, EOFError, HTTPClientError):
            continue
    return None


def check_version():
    global release_info
    with check_lock:
        latest = remote_version()
        newer = None if latest is None else version_number(latest) > version_number(VERSION)
        release_info = dict(checked=int(time.time()), newer=newer, latest=latest)
        return release_info


def check_loop():
    while True:
        try:
            info = check_version()
            time.sleep(21600 if info["newer"] is not None else 900)
        except Exception:
            time.sleep(900)


def cpu_load():
    global cpu_previous
    with cpu_lock:
        parts = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
        total, idle = sum(parts), parts[3] + parts[4]
        previous = cpu_previous
        cpu_previous = (total, idle)
        if not previous or total <= previous[0]:
            return None
        return round(max(0, min(100, 100 * (1 - (idle - previous[1]) / (total - previous[0])))), 1)


def interface_state():
    result = []
    try:
        lines = subprocess.check_output(["ip", "-j", "address", "show"], text=True, timeout=2)
        for link in json.loads(lines):
            name = link["ifname"]
            if name not in ("eth0", "wlan0"):
                continue
            ips = [ip["local"] for ip in link["addr_info"] if ip["family"] == "inet"]
            result.append(dict(name=name, connected="LOWER_UP" in link.get("flags", []),
                               ips=ips, signal=None, ssid=None))
            if name != "wlan0" or not ips:
                continue
            if "192.168.4.1" in ips:
                result[-1]["ssid"] = "Bilderrahmen-Setup"
                continue
            rows = subprocess.check_output(
                ["nmcli", "-t", "-e", "no", "-f", "IN-USE,SIGNAL,SSID", "device", "wifi",
                 "list", "ifname", name, "--rescan", "no"], timeout=3, text=True)
            for row in rows.splitlines():
                if row.startswith("*:"):
                    _, strength, ssid = row.split(":", 2)
                    result[-1].update(signal=int(strength), ssid=ssid)
                    break
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        pass
    return result


def fan_state():
    profile = "standard"
    try:
        model = Path("/proc/device-tree/model").read_text().rstrip("\0")
        config = Path("/boot/firmware/config.txt").read_text()
        match = re.search(r"^# picture_frame fan begin\n# profile (quiet|performance)\n", config, re.M)
        if match:
            profile = match.group(1)
        elif re.search(r"(?m)^\s*dtparam=.*fan_temp", config):
            profile = "custom"
    except OSError:
        model = ""
    return dict(profile=profile, pi5=model.startswith("Raspberry Pi 5"),
                installed=Path("/usr/local/sbin/frame-fan").is_file(),
                pending=Path("/run/picture-frame-fan-pending").exists())


@app.get("/device", dependencies=[Depends(admin)])
def device():
    storage = storage_budget()
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable"):
            mem[key] = int(value.split()[0]) * 1024
    return dict(cpu=cpu_load(), uptime=int(float(Path("/proc/uptime").read_text().split()[0])),
                memory=dict(total=mem["MemTotal"], used=mem["MemTotal"]-mem["MemAvailable"],
                            free=mem["MemAvailable"]),
                storage=storage,
                network=interface_state(), fan=fan_state())


fan_lock = threading.Lock()


@app.put("/device/fan/{profile}", dependencies=[Depends(admin)])
def change_fan(profile: Literal["quiet", "standard", "performance"], request: Request):
    with fan_lock:
        admin(request)
        state = fan_state()
        if not state["pi5"] or not state["installed"]:
            raise HTTPException(409, "Pi 5 und installierter Lüfterdienst erforderlich")
        try:
            subprocess.run(["sudo", "-n", "/usr/local/sbin/frame-fan", profile],
                           check=True, timeout=12, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            raise HTTPException(409, "Profil nicht geändert. Bestehende Lüftereinstellungen prüfen.")
        return fan_state()
