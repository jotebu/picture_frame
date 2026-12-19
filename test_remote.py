"""Local compatibility checks for the WSS 1.0.1 wire format."""
import unittest
from unittest.mock import patch

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from deploy import frame_remote as link


def request(method, path, length=0):
    return dict(method=method, target=path, token="k"*43, length=length,
                content_type="application/octet-stream")


class Policy(unittest.TestCase):
    def test_allowed(self):
        for method, path in (("GET", "/assets/style.css?v=1"), ("GET", "/preview/F%C3%B6n.jpg"),
                             ("POST", "/system/update"), ("GET", "/manage"), ("GET", "/me"),
                             ("PUT", "/settings"), ("DELETE", "/image/demo.png")):
            link.validate(request(method, path))

    def test_public_app_resources(self):
        for variant in ("manifest", "180", "192", "512", "maskable"):
            meta = request("GET", "/assets/frame.svg?variant=" + variant)
            meta["token"] = ""
            self.assertEqual(link.validate(meta), "/assets/frame.svg")

    def test_folder_routes(self):
        for method,url in (("GET","/manage?folder=event"),("GET","/health?device=abc"),
                           ("GET","/logo?folder=abc"),("PUT","/logo?corner=tl&folder=new"),
                           ("PUT","/settings?section=program"),("DELETE","/logo?folder=abc"),
                           ("PUT","/image/a.pdf?folder=notices"),("DELETE","/image/a.jpg?folder=abc")):
            link.validate(request(method,url))

    def test_denied(self):
        for path in ("/remote", "/show", "/state", "/hdmi", "/boot-status", "/image/p.jpg",
                     "//host", "/preview/%2E%2E", "/preview/%2fshow", "/image/a%5cb"):
            with self.assertRaises(ValueError):
                link.validate(request("GET", path))
        for method, path in (("PUT", "/remote"), ("POST", "/setup"), ("POST", "/hdmi")):
            with self.assertRaises(ValueError):
                link.validate(request(method, path))
        with self.assertRaises(ValueError):
            link.validate(request("PUT", "/image/x.jpg", 40 * link.MB + 1))


class Wire(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip(self):
        seen = []

        async def local(req):
            seen.append((req.host, req.path))
            if req.path == "/me":
                return web.json_response({"role": "upload"})
            return web.Response(body=await req.read(), headers={"X-Frame-Version": "test"})

        async def fake_agent(req):
            socket = web.WebSocketResponse(max_msg_size=link.BLOCK+1)
            await socket.prepare(req)
            async with aiohttp.ClientSession() as session:
                for _ in range(2):
                    await link.exchange(socket, session, await socket.receive_json())
            return socket

        app = web.Application()
        app.router.add_get("/test", fake_agent)
        app.router.add_route("*", "/{tail:.*}", local)
        async with TestServer(app) as server, aiohttp.ClientSession() as client:
            with patch.object(link, "ORIGIN", str(server.make_url("/")).rstrip("/")):
                async with client.ws_connect(server.make_url("/test"), max_msg_size=link.BLOCK+1) as ws:
                    for length in (link.BLOCK, 2 * link.BLOCK + 13):
                        await ws.send_json(request("PUT", "/image/Test.JPG", length))
                        self.assertEqual(await ws.receive_str(timeout=5), "send")
                        data = b"x"*length
                        for i in range(0, length, link.BLOCK):
                            await ws.send_bytes(data[i:i+link.BLOCK])
                        info = await ws.receive_json(timeout=5)
                        self.assertEqual(info["status"], 200)
                        result = bytearray()
                        while part := await ws.receive_bytes(timeout=5):
                            result.extend(part)
                        self.assertEqual(result, data)
        self.assertEqual(seen, [("frame-remote.invalid", "/me"),
                                ("frame-remote.invalid", "/image/Test.JPG")]*2)
