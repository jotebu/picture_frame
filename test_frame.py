import io
import importlib.util
import os
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

import app


class StartupTests(unittest.TestCase):
    def test_start_profile(self):
        from deploy.start_profile import configure, START, THEME
        for existing in (None, "XKB_DEFAULT_LAYOUT=de\nXCURSOR_THEME=Adwaita"):
            with tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                folder = home / ".config/labwc"
                folder.mkdir(parents=True)
                auto, env = folder / "autostart", folder / "environment"
                script = "#!/bin/sh\nsystemctl --user restart frame-kiosk.service &\n"
                auto.write_text(script)
                if existing:
                    env.write_text(existing)
                configure(home)
                configure(home)
                self.assertEqual(auto.read_text().count(START), 1)
                self.assertLess(auto.read_text().index(START), auto.read_text().index("systemctl"))
                self.assertEqual(env.read_text().count(THEME), 1)
                cursor = (home / ".icons/picture-frame-blank/cursors/left_ptr").read_bytes()
                self.assertEqual((cursor[:4], len(cursor), cursor[-4:]), (b"Xcur", 68, bytes(4)))
                configure(home, restore=True)
                self.assertEqual(auto.read_text(), script)
                self.assertEqual(env.read_text() if env.exists() else None, existing)


class FrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        app.DATA = base
        app.CONFIG = base / "settings.json"
        app.AUTH = base / "auth.json"
        app.MEDIA = base / "bilder"
        app.MEDIA.mkdir()
        app.CACHE = base / "cache"
        app.SETUP = base / "setup-code"
        app.SETUP.write_text("test-only-code")
        cls.client = TestClient(app.app)
        cls.client.__enter__()
        cls.credentials = {"username": "andy", "password": "test-only-secret", "code": "test-only-code"}
        cls.client.post("/setup", headers={"x-frame": "login"}, json=cls.credentials).raise_for_status()
        token = cls.client.post("/login", headers={"x-frame": "login"},
                                json=cls.credentials).json()["token"]
        cls.auth = {"x-frame": token}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def test_admin_roles(self):
        def login(data):
            response = self.client.post("/login", headers={"x-frame":"login"}, json=data)
            response.raise_for_status()
            return {"x-frame":response.json()["token"]}

        data = {"username":"second", "password":"second-test-only", "role":"admin"}
        url = "/users/second"
        change = self.client.patch
        self.assertEqual(change("/users/andy",headers=self.auth,json={"role":"upload"}).status_code,409)
        self.assertEqual(self.client.delete("/users/andy",headers=self.auth).status_code,409)
        self.assertEqual(self.client.post("/users",headers=self.auth,json=dict(data,role="invalid")).status_code,422)
        self.client.post("/users",headers=self.auth,json=data).raise_for_status()
        second = login(data)
        listing = self.client.get("/manage",headers=second).json()["users"]
        self.assertEqual(listing,[{"username":"second","role":"admin"}])
        self.assertEqual(self.client.get("/manage",headers=self.auth).json()["users"],listing)
        for role in ("admin","upload"):
            self.assertEqual(change("/users/andy",headers=second,json={"role":role}).status_code,409)
        self.assertEqual(self.client.delete("/users/andy",headers=second).status_code,409)
        self.assertTrue(app.accounts()["andy"]["primary"])
        self.assertEqual(app.accounts()["andy"]["role"], "admin")
        self.assertTrue(all(set(u)=={"username","role"} for u in listing))
        self.assertEqual(self.client.delete(url,headers=second).status_code,409)
        self.assertEqual(change(url,headers=self.auth,json={"role":"bad"}).status_code,422)
        change(url,headers=self.auth,json={"role":"upload"}).raise_for_status()
        self.assertEqual(self.client.get("/me",headers=second).status_code,401)
        guest = login(data)
        self.assertNotIn("users",self.client.get("/manage",headers=guest).json())
        self.assertEqual(change(url,headers=guest,json={"role":"admin"}).status_code,403)
        change(url,headers=self.auth,json={"role":"admin"}).raise_for_status()
        self.assertEqual(self.client.get("/me",headers=guest).status_code,401)
        second = login(data)
        self.client.get("/manage",headers=second).raise_for_status()
        self.client.delete(url,headers=self.auth).raise_for_status()
        self.assertEqual(self.client.get("/me",headers=second).status_code,401)

    def test_primary_upgrade(self):
        from unittest.mock import patch
        self.assertTrue(app.accounts()["andy"]["primary"])
        with patch.object(app, "AUTH", app.DATA / "legacy.json"):
            app.save(app.AUTH, {"owner":{"role":"admin"}, "admin2":{"role":"admin"},
                                "member":{"role":"upload"}})
            migrated = app.accounts()
            self.assertTrue(migrated["owner"]["primary"])
            self.assertNotIn("primary", migrated["admin2"])
            self.assertNotIn("primary", migrated["member"])
            app.save(app.AUTH, dict(reversed(list(migrated.items()))))
            self.assertTrue(app.accounts()["owner"]["primary"])
            self.assertNotIn("primary", app.accounts()["admin2"])

    def test_remote_pairing(self):
        host = app.DATA / "remote-host"
        host.write_text("frame.example.org")
        runtime = app.DATA / "runtime"
        runtime.mkdir()
        (runtime / "status").write_text(app.json.dumps({"time":time.monotonic(),"revision":"","state":"disabled"}))
        path = app.DATA / "remote.json"
        self.addCleanup(path.unlink, missing_ok=True)
        with patch.object(app, "REMOTE_HOST", host), patch.object(app, "REMOTE_RUNTIME", runtime):
            put = lambda **data: self.client.put("/remote", headers=self.auth, json=data)
            self.assertEqual(put(enabled=True).status_code, 400)
            self.assertEqual(put(enabled=True, key="invalid").status_code, 400)
            key = "a"*64
            response = put(enabled=True, key=key)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(key, response.text)
            self.assertTrue(response.json()["configured"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            cfg = app.remote_config()
            (runtime / "status").write_text(app.json.dumps({"time":time.monotonic(),
                "revision":cfg["revision"],"state":"connected"}))
            result = self.client.get("/manage", headers=self.auth)
            self.assertNotIn(key, result.text)
            self.assertEqual(result.json()["remote"]["state"], "connected")
            remote = {**self.auth, "Host":"frame-remote.invalid"}
            self.assertEqual(self.client.put("/remote", headers=remote, json={"enabled":False}).status_code, 403)
            self.assertFalse(put(enabled=False).json()["enabled"])
            self.assertTrue(put(enabled=True).json()["enabled"])
            self.assertEqual(app.remote_config()["key"], key)

    def test_web_app(self):
        page = self.client.get("/").text
        url = "/assets/frame.svg?variant="
        self.assertIn('rel="manifest" href="' + url + 'manifest"', page)
        self.assertIn('href="' + url + '180"', page)
        response = self.client.get(url + "manifest")
        self.assertEqual(response.headers["content-type"], "application/manifest+json")
        manifest = response.json()
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["display_override"][0], "fullscreen")
        icons = {icon["src"]: int(icon["sizes"].split("x")[0]) for icon in manifest["icons"]}
        self.assertEqual(icons, {url+"192":192, url+"512":512, url+"maskable":512})
        icons[url+"180"] = 180
        for src, size in icons.items():
            reply = self.client.get(src)
            self.assertEqual(reply.headers["content-type"], "image/png")
            with Image.open(io.BytesIO(reply.content)) as image:
                self.assertEqual(image.size, (size, size))
                self.assertIsNotNone(image.getbbox())
                self.assertGreater(len(set(image.resize((16,16)).getdata())), 4)
        self.assertEqual(self.client.get(url+"4096").status_code, 404)

    @unittest.skipUnless(importlib.util.find_spec("cryptography"), "python3-cryptography")
    def test_device_login(self):
        import base64
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, utils
        key = ec.generate_private_key(ec.SECP256R1())
        public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        login = lambda body: self.client.post("/login", headers={"x-frame":"login"}, json=body)
        first = login(dict(self.credentials,public_key=base64.b64encode(public).decode()))
        first.raise_for_status()
        device = first.json()["device"]
        def proof():
            nonce = self.client.get("/health?device="+device).json()["challenge"]
            sig = key.sign(nonce.encode(),ec.ECDSA(hashes.SHA256()))
            raw = b"".join(x.to_bytes(32, "big") for x in utils.decode_dss_signature(sig))
            return dict(username="andy",password="",device=device,signature=base64.b64encode(raw).decode())
        body = proof()
        session = login(body)
        session.raise_for_status()
        self.assertEqual(login(body).status_code,401)
        self.client.post("/logout", headers={"x-frame": session.json()["token"]}).raise_for_status()
        self.assertEqual(login(proof()).status_code,401)
        self.assertEqual(self.client.get("/me",headers={"x-frame": first.json()["token"]}).status_code,401)

    def test_optional_group_logo(self):
        buf = io.BytesIO()
        Image.new("RGB",(32,32),"orange").save(buf,"PNG")
        png = buf.getvalue()
        def edit(key, logo=b"", remove=False):
            body = dict(name="Ohne Logo", removeLogo=remove)
            corner = app.position("tl", app.logo_info())
            result = self.client.put("/logo?folder="+key+"&corner="+corner, headers=self.auth,
                                     content=app.json.dumps(body).encode()+b"\n"+logo)
            result.raise_for_status()
            return result.json()["folder"]
        key = edit("new")
        url = "/logo?folder="+key
        try:
            meta = self.client.get("/manage",headers=self.auth).json()["folders"][key]
            self.assertTrue(meta["group"])
            self.assertIsNone(meta["logo"])
            self.assertEqual(self.client.get(url,headers=self.auth).status_code,404)
            self.client.put("/image/test.png?folder="+key,headers=self.auth,content=png).raise_for_status()
            def item():
                return next(m for m in app.playlist()["items"].values() if m["folder"]==key)
            self.assertNotIn("logo",item())
            edit(key,png)
            revision = item()["logo"]
            edit(key)
            self.assertEqual(item()["logo"],revision)
            edit(key,remove=True)
            self.assertNotIn("logo",item())
            self.assertEqual(self.client.get(url,headers=self.auth).status_code,404)
        finally:
            self.client.delete(url,headers=self.auth).raise_for_status()

    def test_combined_display_settings(self):
        with patch.object(app, "CONFIG", app.DATA / "combined-test.json"):
            app.save(app.CONFIG, {"order":["first.jpg","second.jpg"]})
            values = dict(seconds=12, event_name="Sommerfest", event_position="bc", event_transparency=73, event_background="#334455",
                          announcement_seconds=30, order=["event.jpg"])
            self.client.put("/settings?section=display_all", headers=self.auth, json=values).raise_for_status()
            stored = app.json.loads(app.CONFIG.read_text())
            self.assertEqual(stored["order"],["first.jpg","second.jpg"])
            for field in ("seconds","event_name","event_position","event_transparency","event_background","announcement_seconds"):
                self.assertEqual(values[field],stored[field])
            route = "/settings?section=display_fields"
            for change in ({"event_background":"#1277aa"},{"event_transparency":0},{"seconds":7}):
                self.assertEqual(self.client.put(route, headers=self.auth,json=change).json(),change)
            self.assertEqual(self.client.put(route,headers=self.auth,json={"seconds":0}).status_code,400)
            saved = app.json.loads(app.CONFIG.read_text())
            self.assertEqual(saved,dict(stored,event_background="#1277aa",event_transparency=0,seconds=7))

    def test_local_group_network(self):
        def allowed(peer, local="192.168.39.121", host="bilderrahmen.local"):
            req = SimpleNamespace(client=SimpleNamespace(host=peer), scope={"server":(local,8080)},
                                  headers={"host":host,"x-forwarded-for":"192.168.39.12"})
            return app.local_group_access(req)
        addr = dict(family="inet", local="192.168.39.121", prefixlen=25)
        link = dict(ifname="wlan0",flags=["LOWER_UP"],addr_info=[addr])
        with patch.object(app.socket,"gethostname",return_value="bilderrahmen"), \
                patch.object(app.subprocess,"check_output",side_effect=lambda *a,**kw: app.json.dumps([link])):
            self.assertTrue(allowed("192.168.39.12"))
            self.assertFalse(allowed("192.168.39.130"))
            self.assertFalse(allowed("192.168.38.12"))
            self.assertFalse(allowed("127.0.0.1","127.0.0.1","frame-remote.invalid"))
            self.assertFalse(allowed("192.168.39.12",host="frame-remote.invalid"))
            self.assertFalse(allowed("192.168.39.12",local="192.168.39.99"))
            link["ifname"]="eth0"
            self.assertTrue(allowed("192.168.39.22",host="192.168.39.121:8080"))
            link["ifname"]="tun0"
            self.assertFalse(allowed("192.168.39.22"))
            link["ifname"]="wlan0"
            addr.update(local="192.168.4.1",prefixlen=24)
            self.assertFalse(allowed("192.168.4.2","192.168.4.1","192.168.4.1"))
        with patch.object(app.subprocess,"check_output",side_effect=OSError):
            self.assertFalse(allowed("192.168.39.22"))

    @patch.object(app,"local_group_access",return_value=True)
    def test_z_group_access(self, local):
        buf = io.BytesIO()
        Image.new("RGB",(32,32),"orange").save(buf,"PNG")
        png = buf.getvalue()
        def create(name, corner="tl"):
            payload = app.json.dumps(dict(name=name)).encode()+b"\n"+png
            return self.client.put("/logo?folder=new&corner="+corner,headers=self.auth,content=payload)
        self.client.put("/logo?corner=tr",headers=self.auth,content=png).raise_for_status()
        self.assertEqual(create("Test","tr").status_code,409)
        self.assertEqual(create("../Test").status_code,400)
        ids = [create(name).json()["folder"] for name in ("Bären 1","Rot","Gelb","Blau","Grün","Rosa")]
        self.assertEqual(create("Siebte").status_code,409)
        self.assertTrue((app.DATA/"ordner"/"Bären 1").is_dir())
        users = app.accounts()
        self.assertNotIn("hash",users["Bären 1"])
        users["Bären 1"].update(hash="legacy",salt="legacy",devices={"legacy":{}})
        app.save(app.AUTH, users)
        app.migrate_group_accounts()
        self.assertFalse(set(app.accounts()["Bären 1"]) & {"hash","salt","devices"})
        self.assertIn("hash",app.accounts()["andy"])
        def signin(name):
            return self.client.post("/login",headers={"x-frame":"login"},json=dict(username=name))
        with patch.object(app,"last_failure",0):
            self.assertEqual(signin("andy").status_code,401)
        login = signin("Bären 1")
        login.raise_for_status()
        group = {"x-frame":login.json()["token"]}
        self.assertEqual(self.client.post("/me/password",headers=group,
            json=dict(current="",password="test-account-change",repeat="test-account-change")).status_code,403)
        local.return_value=False
        with patch.object(app,"last_failure",0):
            self.assertEqual(signin("Bären 1").status_code,401)
        self.assertEqual(self.client.get("/me",headers=group).status_code,401)
        local.return_value=True
        self.assertEqual(self.client.get("/me",headers=group).json()["folder"],ids[0])
        own = "?folder="+ids[0]
        self.client.put("/image/test.png"+own,headers=group,content=png).raise_for_status()
        self.client.get("/preview/test.png"+own,headers=group).raise_for_status()
        listing = self.client.get("/manage"+own,headers=group).json()
        self.assertEqual(listing["settings"]["order"],["test.png"])
        self.assertNotIn("users",listing)
        self.assertNotIn("folders",listing)
        self.assertTrue(listing["groupLogo"])
        badge = self.client.get("/me/logo",headers=group)
        badge.raise_for_status()
        self.assertEqual(badge.content,self.client.get("/logo"+own,headers=self.auth).content)
        self.assertEqual(self.client.get("/logo?folder="+ids[1],headers=group).status_code,403)
        local.return_value=False
        self.assertEqual(self.client.get("/me/logo",headers=group).status_code,401)
        local.return_value=True
        for folder in ("",ids[1],"event","notices",".."):
            query = "?folder="+folder
            for method,path in (("PUT","/image/test.png"),("DELETE","/image/test.png"),
                                ("GET","/preview/test.png"),("GET","/manage")):
                self.assertEqual(self.client.request(method,path+query,headers=group).status_code,403)
        self.assertEqual(self.client.put("/settings",headers=group,json={}).status_code,403)
        self.assertEqual(self.client.delete("/logo"+own,headers=group).status_code,403)
        self.client.put("/logo?corner=tl",headers=self.auth).raise_for_status()
        meta = next(v for v in app.playlist()["items"].values() if v["folder"]==ids[0])
        self.assertNotEqual(meta["corner"],"tl")
        self.client.delete("/image/test.png"+own,headers=group).raise_for_status()
        for key in ids:
            self.client.delete("/logo?folder="+key,headers=self.auth).raise_for_status()
        self.assertEqual(self.client.get("/me",headers=group).status_code,401)
        self.assertFalse((app.DATA/"ordner"/"Bären 1").exists())
        self.client.delete("/logo",headers=self.auth).raise_for_status()

    @unittest.skipUnless(app.shutil.which("pdftoppm") and app.shutil.which("pdfinfo"), "poppler-utils")
    def test_z_notices(self):
        buf = io.BytesIO()
        Image.new("RGB",(70,90),"red").save(buf,"PDF",save_all=True,
                                            append_images=[Image.new("RGB",(70,90),"green")])
        self.assertEqual(self.client.put("/image/a.pdf",headers=self.auth,content=buf.getvalue()).status_code,400)
        url = "/image/a.pdf?folder=notices"
        self.client.put(url,headers=self.auth,content=buf.getvalue()).raise_for_status()
        self.client.put("/settings?section=program",headers=self.auth,json={"announcement_seconds":37}).raise_for_status()
        items = [m for m in app.playlist()["items"].values() if m["folder"]=="notices"]
        self.assertEqual([m["page"] for m in items],[1,2])
        self.assertEqual(items[0]["seconds"],37)
        self.client.get(url+"&page=2",headers=self.auth).raise_for_status()
        preview = "/preview/a.pdf?folder=notices"
        for query, limit in [("", 360), ("&large=true", 1440)]:
            response = self.client.get(preview+query, headers=self.auth)
            self.assertEqual(response.headers["content-type"], "image/jpeg")
            with Image.open(io.BytesIO(response.content)) as first:
                self.assertLessEqual(first.height, limit)
                self.assertGreater(first.getpixel((4,4))[0], 200)
                self.assertLess(first.getpixel((4,4))[1], 40)
        self.assertEqual(self.client.delete(url+"&revision=stale",headers=self.auth).status_code,409)
        revision = self.client.get("/manage?folder=notices",headers=self.auth).json()["images"]["a.pdf"]
        self.client.delete(url+"&revision="+revision,headers=self.auth).raise_for_status()

    def test_playback_history(self):
        request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"),
                                  headers={"host":"127.0.0.1:8080","x-frame":"kiosk"})
        plan = [["a","Allgemein","a.jpg",0,1], ["n","Ankündigungen","Info.pdf",1,3]]
        def record(run, seq, kind="show", session="tv"):
            return app.PlaybackEntry(session=session, run=run, seq=seq, at=10000*run+seq,
                                     elapsed=10000*run+seq*1500, kind=kind, item="a" if seq==1 else "n",
                                     mode="Liste", plan=plan if seq==1 else None)
        self.assertEqual(self.client.post("/play-log", headers=self.auth,
                         json=record(1,1).dict()).status_code,403)
        self.assertEqual(self.client.get("/manage?history=true").status_code,401)
        with self.assertRaises(app.HTTPException) as denied:
            app.manage(request, user={"role":"group"}, history=True)
        self.assertEqual(denied.exception.status_code,403)
        for run in range(1,5):
            for seq in range(1,5):
                app.log_play(request,record(run,seq))
                app.log_play(request,record(run,seq))
        rows = self.client.get("/manage?history=true",headers=self.auth).json()
        self.assertEqual([r["started"] for r in rows],[40001,30001,20001])
        self.assertEqual([r["status"] for r in rows],["live","done","done"])
        self.assertEqual(rows[1]["plan"],plan)
        self.assertEqual([e["duration"] for e in rows[1]["events"]],[1500,1500,1500,5500])
        self.assertIsNone(rows[0]["events"][-1]["duration"])
        with app.closing(app.journal()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM plays").fetchone()[0],12)
        app.log_play(request,record(5,1,"skip"))
        app.log_play(request,record(5,2))
        app.log_play(request,record(1,1,session="restart"))
        rows = app.playback_history()
        self.assertEqual(rows[1]["status"],"interrupted")
        self.assertEqual(rows[1]["events"][0]["kind"],"skip")
        self.assertEqual(rows[2]["events"][-1]["duration"],7000)

    def test_ui_version(self):
        page = self.client.get("/")
        self.assertIn("/assets/admin.js?v=" + app.VERSION, page.text)
        self.assertNotIn("__FRAME_VERSION__", page.text)
        self.assertEqual(page.headers["X-Frame-Version"], app.VERSION)
        self.assertIn('id="newrole"',page.text)
        self.assertEqual(page.text.count("/assets/frame.svg?v=" + app.VERSION), 2)
        icon = self.client.get("/assets/frame.svg")
        self.assertEqual(icon.status_code, 200)
        self.assertIn("<svg", icon.text)
        splash = self.client.get("/assets/boot.png")
        self.assertEqual(splash.status_code, 200)
        with Image.open(io.BytesIO(splash.content)) as art:
            self.assertEqual(art.size, (1672, 941))
            art.verify()
        self.assertIn("/assets/boot.png", self.client.get("/show", headers=self.auth).text)

    def test_roles(self):
        self.assertEqual(self.client.post("/setup", headers={"x-frame":"login"}, json=self.credentials).status_code,403)
        data = {"username":"guest", "password":"upload-only-test"}
        self.client.post("/users", headers=self.auth, json=data).raise_for_status()
        token = self.client.post("/login", headers={"x-frame":"login"}, json=data).json()["token"]
        guest = {"x-frame":token}
        buf = io.BytesIO()
        Image.new("RGB",(10,10)).save(buf,"PNG")
        url = "/image/example.png"
        self.client.put(url,headers=guest,content=buf.getvalue()).raise_for_status()
        self.client.put(url,headers=guest,content=buf.getvalue()).raise_for_status()
        listing = self.client.get("/manage",headers=guest).json()
        self.assertEqual(set(listing),{"settings","images","videos","folders","folder"})
        self.assertEqual(set(listing["settings"]),{"order"})
        self.assertIn("example.png", listing["images"])
        self.assertTrue({"", "event", "notices"} <= set(listing["folders"]))
        self.client.get("/preview/example.png",headers=guest).raise_for_status()
        self.client.delete(url,headers=guest).raise_for_status()
        for folder in ("event", "notices"):
            urls = ["/image/role-"+name+".png?folder="+folder for name in ("a","b")]
            for path in urls:
                self.client.put(path,headers=guest,content=buf.getvalue()).raise_for_status()
            manage = "/manage?folder="+folder
            order = self.client.get(manage, headers=guest).json()["settings"]["order"][::-1]
            response = self.client.put("/settings?section=order&folder="+folder,headers=guest,
                                       json={"order":order})
            if folder=="event":
                response.raise_for_status()
                self.assertEqual(order,self.client.get(manage,headers=guest).json()["settings"]["order"])
            else:
                self.assertEqual(response.status_code,403)
            for path in urls:
                self.client.delete(path,headers=guest).raise_for_status()
        for method,path in [("GET","/logo"),("PUT","/logo?corner=tl"),("DELETE","/logo"),("GET","/wifi"),("POST","/wifi/hotspot"),("GET","/manage?history=true"),("GET","/device"),("PUT","/device/fan/quiet"),("DELETE","/users/andy"),("GET",url),("PUT","/settings?section=display_fields"),("PUT","/settings?section=order"),("POST","/users"),
                            ("PUT","/remote"),("PUT","/settings"),("POST","/system/reboot")]:
            self.assertEqual(self.client.request(method,path,headers=guest,json=data).status_code,403)
        second = self.client.post("/login", headers={"x-frame":"login"}, json=data).json()["token"]
        self.client.post("/logout", headers={"x-frame":second}).raise_for_status()
        self.client.delete("/users/guest",headers=self.auth).raise_for_status()
        self.assertEqual(self.client.get("/me",headers=guest).status_code,401)

    def test_logo(self):
        buf = io.BytesIO()
        Image.new("RGBA", (40,20), (0,100,150,80)).save(buf, "PNG")
        before = app.catalog()["settings"]["order"]
        self.client.put("/logo?corner=tl", headers=self.auth, content=buf.getvalue()).raise_for_status()
        self.assertEqual(app.catalog()["settings"]["order"], before)
        for corner in ["tl","tr","bl","br"]:
            self.client.put("/logo?corner=" + corner, headers=self.auth).raise_for_status()
            self.assertEqual(app.catalog()["logo"]["corner"], corner)
        self.assertEqual(self.client.put("/logo?corner=no", headers=self.auth).status_code,422)
        self.assertEqual(self.client.put("/logo?corner=br", headers=self.auth,content=b"bad").status_code,400)
        img = Image.open(io.BytesIO(self.client.get("/logo",headers=self.auth).content))
        self.assertEqual(img.getpixel((0,0))[3],80)
        self.client.delete("/logo",headers=self.auth).raise_for_status()
        self.assertIsNone(app.catalog()["logo"])

    def test_logo_slots(self):
        for slot, alpha in (("fixed",255), ("custom",80)):
            buf = io.BytesIO()
            Image.new("RGBA",(40,20),(1,2,3,alpha)).save(buf,"PNG")
            self.client.put("/logo?slot="+slot+"&corner=tl&style=soft",headers=self.auth,
                            content=buf.getvalue()).raise_for_status()
        for style in ["corner", "soft", "plain"]:
            for slot, alpha in (("custom",80), ("fixed",255)):
                response = self.client.put("/logo?corner=br&style="+style+"&slot="+slot,headers=self.auth)
                self.assertEqual(response.json()["style"],style)
                self.assertEqual(app.logo_info()["slot"],slot)
                image = Image.open(io.BytesIO(self.client.get("/logo",headers=self.auth).content))
                self.assertEqual(image.getpixel((0,0))[3],alpha)
        self.assertEqual(self.client.put("/logo?corner=tl&style=bad", headers=self.auth).status_code,422)
        self.client.delete("/logo?slot=custom",headers=self.auth).raise_for_status()
        self.assertEqual(app.logo_info()["slot"], "fixed")
        self.client.delete("/logo?slot=fixed",headers=self.auth).raise_for_status()
        self.assertIsNone(app.logo_info())

    def test_password_for_both_roles(self):
        for role in ("upload", "admin"):
            name = "change-" + role
            data = dict(username=name, role=role, password="original-test-pass")
            self.client.post("/users", headers=self.auth, json=data).raise_for_status()
            def login():
                return {"x-frame":self.client.post("/login", headers={"x-frame":"login"},
                                                   json=data).json()["token"]}
            token = login()
            payload = dict(current=data["password"], password="new-test-password",
                           repeat="new-test-password", username="andy", role="admin")
            self.assertEqual(self.client.post("/me/password", headers=token,
                                             json=dict(payload, repeat="different")).status_code, 400)
            self.client.post("/me/password", headers=token, json=payload).raise_for_status()
            self.assertEqual(self.client.get("/me",headers=token).status_code,401)
            data["password"] = payload["password"]
            self.assertEqual(self.client.get("/me",headers=login()).json()["role"],role)
            self.assertTrue(app.accounts()["andy"]["primary"])
            self.client.delete("/users/"+name,headers=self.auth).raise_for_status()
        self.assertEqual(self.client.post("/me/password",json=payload).status_code,401)

    def test_version_refresh(self):
        def head(char):
            return SimpleNamespace(stdout=char * 40 + "\trefs/heads/main\n")

        with patch.object(app, "VERSION", "1.1.6"), patch.object(
            app.subprocess, "run", side_effect=[head("a"), head("b"), head("c"), head("d"),
                                               head("x"), subprocess.TimeoutExpired("git", 12)]
        ), patch.object(app.urllib.request, "urlopen", side_effect=[
            io.BytesIO(b"1.1.6"), io.BytesIO(b"1.1.8\n"), OSError(), io.BytesIO(b"1.1.9"),
            io.BytesIO(b"1.1.2"), io.BytesIO(b"invalid")
        ]) as fetch:
            self.assertEqual(app.remote_version(), "1.1.6")
            self.assertEqual(app.remote_version(), "1.1.8")
            self.assertIn("/" + "b" * 40 + "/VERSION", fetch.call_args.args[0].full_url)
            self.assertEqual(app.remote_version(), "1.1.9")
            self.assertTrue(fetch.call_args.args[0].full_url.endswith("?ref=" + "c" * 40))
            self.assertIsNone(app.remote_version())
            self.assertIsNone(app.remote_version())
            self.assertIsNone(app.remote_version())
            self.assertEqual(fetch.call_count, 6)

    def test_update_jump(self):
        with patch.object(app, "VERSION", "1.1.6"), patch.object(app, "release_info", {}), \
                patch.object(app, "remote_version", return_value="1.1.8"), \
                patch.object(app.subprocess, "run") as call:
            response = self.client.post("/system/update", headers=self.auth, json={"password":""})
            self.assertEqual(response.status_code, 200)
            self.assertIn("previous_job", response.json())
            call.assert_called_once()
            self.assertEqual(call.call_args.args[0][-1], "update")

    def test_no_update(self):
        self.assertGreater(app.version_number("1.0.10"),app.version_number("1.0.9"))
        with patch.object(app, "check_version", return_value={"newer":False}), patch.object(app.subprocess,"run") as call:
            result = self.client.post("/system/update", headers=self.auth, json={"password":""})
            self.assertTrue(result.json()["current"])
            call.assert_not_called()

    def test_budget(self):
        unit = 1024**2
        disk = SimpleNamespace(total=100*unit, used=80*unit, free=19*unit)
        with patch.object(app.shutil, "disk_usage", return_value=disk), patch.object(app, "conversion", None):
            self.assertEqual(app.storage_budget(),dict(total=90*unit, used=80*unit, free=10*unit))
            self.assertGreater(app.reserve_conversion(app.DATA/"test.tmp"),0)
            self.assertEqual(app.storage_budget()["free"],0)
            self.assertEqual(self.client.put("/image/full.jpg",headers=self.auth,content=b"data").status_code,507)
            self.assertFalse((app.MEDIA/"full.jpg").exists())
            app.conversion = None
            disk.used = 91*unit
            self.assertEqual(app.storage_budget()["free"],0)

    def test_fan_profiles(self):
        from deploy.fan import changed_config, PROFILES
        base = "[all]\ndtparam=audio=on\n"
        quiet = changed_config(base,"quiet")
        self.assertIn("fan_temp0=55000",quiet)
        self.assertIn("fan_temp3_speed=255",quiet)
        for profile, temps in PROFILES.items():
            self.assertLessEqual(temps[-1],75000)
            self.assertEqual(changed_config(changed_config(quiet,profile),"standard"),base)
        with self.assertRaises(ValueError):
            changed_config(base+"dtparam=fan_temp0=52000","quiet")
        with self.assertRaises(ValueError):
            changed_config(base,"off")

    def test_auth(self):
        for url in ("/state", "/manage", "/image/x.jpg", "/show"):
            self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.post("/system/reboot", json={"password": ""}).status_code, 401)

    def test_mobile_preview(self):
        buf = io.BytesIO()
        Image.new("RGB", (800, 1600)).save(buf, "JPEG")
        url = "/image/portrait.jpg"
        self.client.put(url, headers=self.auth, content=buf.getvalue()).raise_for_status()
        try:
            for suffix, size in [("", (180, 360)), ("?large=true", (720, 1440))]:
                response = self.client.get("/preview/portrait.jpg" + suffix, headers=self.auth)
                response.raise_for_status()
                with Image.open(io.BytesIO(response.content)) as photo:
                    self.assertEqual(photo.size, size)
        finally:
            self.client.delete(url, headers=self.auth)

    def test_upload(self):
        for ext, fmt in app.TYPES.items():
            buf = io.BytesIO()
            Image.new("RGB", (50, 20)).save(buf, fmt)
            url = "/image/foo" + ext
            self.assertEqual(self.client.put(url, headers=self.auth, content=buf.getvalue()).status_code, 200)
            self.assertEqual(self.client.get(url, headers=self.auth).content, buf.getvalue())
            self.assertEqual(self.client.get("/preview/foo" + ext, headers=self.auth).status_code, 200)
            self.assertEqual(self.client.delete(url, headers=self.auth).status_code, 200)
        for name in ("bad.jpg", "bad.html", ".hidden.jpg"):
            self.assertEqual(self.client.put("/image/" + name, content=b"bad", headers=self.auth).status_code, 400)

    def test_phone_photos(self):
        buf = io.BytesIO()
        first = Image.new("RGB", (64, 48), "red")
        Image.init()
        if "MPO" in Image.SAVE_ALL:
            first.save(buf, "MPO", save_all=True, append_images=[Image.new("RGB", (64, 48), "blue")])
        else:
            first.save(buf, "JPEG")
        url = "/image/phone.JPG"
        payload = buf.getvalue()
        self.client.put(url, headers=self.auth, content=payload).raise_for_status()
        self.assertEqual(self.client.get(url, headers=self.auth).content, payload)
        self.client.get("/preview/phone.JPG", headers=self.auth).raise_for_status()
        self.client.delete(url, headers=self.auth).raise_for_status()
        self.assertLessEqual(8064 * 6048, app.photo_limit("JPEG"))
        self.assertGreater(8064 * 6048, app.photo_limit("PNG"))
        png = io.BytesIO()
        first.save(png, "PNG")
        for data, reason in [(png.getvalue(), "PNG statt JPEG"), (b"", "leer"),
                             (b"\x00\x00\x00\x18ftypheic", "exportieren")]:
            result = self.client.put(url, headers=self.auth, content=data)
            self.assertEqual(result.status_code, 400)
            self.assertIn(reason, result.json()["detail"])
        self.assertFalse((app.MEDIA / "phone.JPG").exists())

    def test_folder(self):
        path = app.MEDIA / "neu.jpg"
        path.write_bytes(b"partial")
        key = app.catalog()["images"][path.name]
        path.write_bytes(b"longer-content")
        self.assertNotEqual(app.catalog()["images"][path.name], key)
        path.unlink()
        self.assertNotIn(path.name, app.catalog()["images"])
        path.symlink_to(app.AUTH)
        self.assertEqual(self.client.get("/image/neu.jpg", headers=self.auth).status_code, 403)
        path.unlink()

    def test_config(self):
        settings = {"seconds": 9, "rotation": 270, "motion": True, "transition": "wipe"}
        self.assertEqual(self.client.put("/settings", headers=self.auth, json=settings).status_code, 200)
        self.assertEqual(app.catalog()["settings"]["rotation"], 270)
        for data in ({"resolution": "4k"}, {"blur": 101}, {"dim": -1}, {"feather": 26},
                     {"event_background":"red"}, {"event_transparency": -1}, {"event_transparency": 101},
                     {"seconds": 0}, {"rotation": 10}, {"duration": 9000}, {"background": "red"}):
            self.assertGreaterEqual(self.client.put("/settings", headers=self.auth, json=data).status_code, 400)

    def test_video(self):
        source = app.DATA / "phone.mov"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=120x240:duration=1",
                        "-c:v", "libx264", str(source)], check=True)
        self.assertEqual(self.client.put("/image/phone.mov", headers=self.auth,
                                         content=source.read_bytes()).status_code, 200)
        for _ in range(30):
            if app.catalog(True)["videos"]["phone.mov"] != "pending":
                break
            time.sleep(1)
        self.assertEqual(app.catalog()["videos"]["phone.mov"], "ready")
        self.assertIn("phone.mov", app.catalog()["settings"]["order"])
        self.assertEqual(self.client.get("/preview/phone.mov", headers=self.auth).status_code, 200)
        self.assertEqual(self.client.get("/image/phone.mov", headers=self.auth).headers["content-type"], "video/mp4")


class HdmiTests(unittest.TestCase):
    def test_output_modes(self):
        from deploy import hdmi
        report = """DP-1
    800x600 px, 60.000000 Hz (current)
HDMI-A-1
    1280x720 px, 60.000000 Hz
HDMI-A-2 "TV"
    3840x2160 px, 30.000000 Hz (preferred, current)
    1920x1080 px, 50.000000 Hz
    1920x1080 px, 60.000000 Hz
"""
        with patch.object(hdmi, "randr", return_value=report) as run:
            self.assertIn("nicht verfügbar", hdmi.apply("hd"))
            run.assert_called_once_with()
            hdmi.apply("fhd")
            self.assertEqual(run.call_args_list[2].args,
                             ("--output", "HDMI-A-2", "--mode", "1920x1080@60.000Hz"))
        changed = report.replace("preferred, current", "preferred").rstrip() + " (current)"
        with patch.object(hdmi, "randr", return_value=changed) as run:
            hdmi.apply("auto")
            self.assertEqual(run.call_args_list[1].args,
                             ("--output", "HDMI-A-2", "--mode", "3840x2160@30.000Hz"))
