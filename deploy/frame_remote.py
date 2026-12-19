"""Outbound, single-purpose companion for the Bilderrahmen WSS 1.0.1 relay."""
import asyncio
import json
import os
import random
import re
import time
from pathlib import Path
from urllib.parse import unquote

import aiohttp
from yarl import URL

HOST = Path("/etc/picture-frame-remote.host")
CONFIG = Path("/var/lib/picture-frame/remote.json")
STATUS = Path("/run/frame-remote/status")
ORIGIN = "http://127.0.0.1:8080"
BLOCK = 65536
MB = 1024**2
ASSETS = {"/", "/health", "/setup", "/assets/admin.js", "/assets/style.css",
          "/assets/logo.css", "/assets/frame.svg"}
DASHBOARD = {
    "GET": r"/(me|manage|device|wifi|logo|preview/[^/]+)",
    "POST": r"/(logout|me/password|users|system/(update|reboot|hostname)|wifi/(scan|use|key|connect|forget|hotspot))",
    "PUT": r"/(settings|image/[^/]+|logo|device/fan/(quiet|standard|performance))",
    "PATCH": r"/users/[^/]+",
    "DELETE": r"/(logo|users/[^/]+|image/[^/]+)",
}
SAFE = {"content-type", "x-frame-version", "content-security-policy", "x-frame-options",
        "x-content-type-options", "referrer-policy"}


def validate(meta):
    method, raw, token, length = (meta[k] for k in ("method", "target", "token", "length"))
    if not re.fullmatch(r"/[!-~]{0,2047}", raw) or "#" in raw:
        raise ValueError()
    encoded = raw.partition("?")[0]
    path = unquote(encoded, errors="strict")
    if (path.count("/") != encoded.count("/") or "//" in path or
            re.search(r"[\x00-\x1f\x7f\\]", path) or set(path.split("/")) & {".", ".."}):
        raise ValueError()
    if method == "GET" and path in ASSETS:
        limit = 0
    elif method == "POST" and path == "/login" and token == "login":
        limit = 4096
    else:
        if not (re.fullmatch(r"[a-zA-Z0-9_-]{43}", token) and
                re.fullmatch(DASHBOARD.get(method, r"(?!)"), path)):
            raise ValueError()
        limit = 0 if method in ("GET", "DELETE") else 2*MB
        if method == "PUT" and path.startswith("/image/"):
            limit = (512 if path.lower().endswith((".mp4", ".mov", ".3gp", ".m4v")) else 40)*MB
        elif method == "PUT" and path == "/logo":
            limit = 8*MB
    if type(length) is not int or not 0 <= length <= limit:
        raise ValueError()
    return path


async def upload(ws, remaining):
    while remaining:
        block = await ws.receive_bytes(timeout=90)
        if not 0 < len(block) <= min(remaining, BLOCK):
            raise ValueError()
        remaining -= len(block)
        yield block


async def answer(ws, code, payload):
    await ws.send_json(dict(status=code, headers={"Content-Type": "application/json"}))
    await ws.send_bytes(json.dumps(payload).encode())
    await ws.send_bytes(b"")


async def exchange(ws, http, meta):
    path = validate(meta)
    if path == "/setup":
        return await answer(ws, 200, {"required": False})
    # Never present the kiosk's trusted loopback Host, even for an authenticated request.
    headers = {"Host": "frame-remote.invalid", "Accept-Encoding": "identity", "X-Frame": meta["token"]}
    body = None
    size = meta["length"]
    if size:
        if path.startswith("/image/") or path == "/logo":
            async with http.get(ORIGIN + "/me", headers=headers, allow_redirects=False) as check:
                if check.status != 200:
                    return await answer(ws, 401, {"detail": "Bitte anmelden"})
                if path == "/logo" and (await check.json())["role"] != "admin":
                    return await answer(ws, 403, {"detail": "Nur Admins"})
        headers.update({"Content-Length": str(size), "Content-Type": meta["content_type"]})
        await ws.send_str("send")
        body = upload(ws, size)
    async with http.request(meta["method"], URL(ORIGIN + meta["target"], encoded=True),
                            data=body, headers=headers, allow_redirects=False) as reply:
        safe = {k: v for k, v in reply.headers.items() if k.lower() in SAFE}
        await ws.send_json(dict(status=reply.status, headers=safe))
        async for part in reply.content.iter_chunked(BLOCK):
            await ws.send_bytes(part)
        await ws.send_bytes(b"")


async def channel(index, states, remote, http, endpoint, key):
    wait = 1
    while True:
        began = time.monotonic()
        try:
            async with remote.ws_connect(endpoint, max_msg_size=BLOCK+1, compress=0,
                                         headers={"Authorization": "Bearer " + key}) as ws:
                states[index] = "connected"
                while True:
                    data = await ws.receive_str(timeout=50)
                    if data == "ping":
                        await ws.send_str("pong")
                    else:
                        await exchange(ws, http, json.loads(data))
        except aiohttp.WSServerHandshakeError as exc:
            states[index] = "rejected" if exc.status in (401, 403, 404) else "offline"
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, RuntimeError, TypeError,
                ValueError, KeyError):
            states[index] = "offline"
        if time.monotonic()-began > 60:
            wait = 1
        await asyncio.sleep(wait + random.random())
        wait = min(45, wait*2)


async def run_link(host, key, states):
    async def no_redirect(*args):
        raise ValueError("Unexpected redirect")
    trace = aiohttp.TraceConfig()
    trace.on_request_redirect.append(no_redirect)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20), trace_configs=[trace],
                                     cookie_jar=aiohttp.DummyCookieJar()) as remote, \
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3600, connect=5, sock_read=120),
                                  auto_decompress=False, cookie_jar=aiohttp.DummyCookieJar()) as local:
        async with asyncio.TaskGroup() as group:
            for i in range(6):
                group.create_task(channel(i, states, remote, local, "wss://" + host + "/_frame/connect", key))


def read_config():
    try:
        cfg = json.loads(CONFIG.read_text())
        if cfg["enabled"] is True and re.fullmatch("[0-9a-f]{64}", cfg["key"]):
            return cfg["revision"], cfg["key"]
        return cfg["revision"], ""
    except (OSError, KeyError, TypeError, ValueError):
        return "", ""


async def main():
    host = HOST.read_text().strip()
    if not re.fullmatch(r"[a-z0-9.-]{3,253}", host):
        raise SystemExit("Serveradresse prüfen")
    previous, task, states = None, None, {}
    while True:
        revision, key = read_config()
        if previous != (revision, key):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            states.clear()
            task = asyncio.create_task(run_link(host, key, states)) if key else None
            previous = revision, key
        if task and task.done():
            task.result()
            raise SystemExit(1)
        state = "starting" if key else "disabled"
        for value in ("connected", "rejected", "offline"):
            if value in states.values():
                state = value
                break
        temp = STATUS.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(revision=revision, state=state, time=time.monotonic())))
        os.replace(temp, STATUS)
        await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
