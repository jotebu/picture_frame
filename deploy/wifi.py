"""Local privileged NetworkManager broker. No passwords in argv or status."""
import json
import logging
import os
import re
import socket
import subprocess
import time
import uuid
from pathlib import Path

import dbus

NM = "org.freedesktop.NetworkManager"
BASE = "/org/freedesktop/NetworkManager"
WIFI = "802-11-wireless"
IFACE = "wlan0"
AP = "Bilderrahmen-Setup"
AP_ID = "e75f6616-2330-4922-beea-d17ba493ad7f"
KEY = Path("/etc/picture-frame/hotspot.key")
SOCK = Path("/run/frame-wifi/control")
CLOCK = time.monotonic
BUS = None


def iface(path, kind):
    return dbus.Interface(BUS.get_object(NM, path, introspect=False), NM + kind)


def prop(path, kind, name):
    return dbus.Interface(BUS.get_object(NM, path, introspect=False),
                          "org.freedesktop.DBus.Properties").Get(NM + kind, name)


def nm(*args, wait=8, check=True):
    return subprocess.run(["/usr/bin/nmcli", "-w", str(wait), *args],
                          capture_output=True, text=True, check=check, timeout=wait + 5,
                          env={"LC_ALL": "C.UTF-8", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}).stdout.rstrip("\n")


def profiles():
    result = {}
    for path in iface(BASE + "/Settings", ".Settings").ListConnections():
        con = iface(path, ".Settings.Connection")
        try:
            settings = con.GetSettings()
        except dbus.DBusException:
            continue
        meta = settings["connection"]
        wifi = settings.get(WIFI, {})
        if (meta["type"] != WIFI or wifi.get("mode", "infrastructure") != "infrastructure"
                or meta.get("interface-name", IFACE) != IFACE or not wifi.get("ssid")):
            continue
        if meta.get("id") != "Frame-" + str(meta["uuid"])[:8]:
            continue  # Leave profiles provisioned outside the dashboard alone.
        name = bytes(wifi["ssid"]).decode("utf-8", "replace")
        result[str(meta["uuid"])] = (name, con, path)
    return result


def active():
    dev = iface(BASE, "").GetDeviceByIpIface(IFACE)
    if prop(dev, ".Device", "State") != 100:
        return "", "", None
    path = prop(dev, ".Device", "ActiveConnection")
    if path == "/":
        return "", "", None
    uid = str(prop(path, ".Connection.Active", "Uuid"))
    if uid == AP_ID:
        return uid, AP, None
    ap = prop(dev, ".Device.Wireless", "ActiveAccessPoint")
    if ap == "/":
        return "", "", None
    return (uid, bytes(prop(ap, ".AccessPoint", "Ssid")).decode("utf-8", "replace"),
            int(prop(ap, ".AccessPoint", "Strength")))


def scan():
    dev = iface(BASE, "").GetDeviceByIpIface(IFACE)
    wireless = iface(dev, ".Device.Wireless")
    last = prop(dev, ".Device.Wireless", "LastScan")
    try:
        wireless.RequestScan(dbus.Dictionary({}, signature="sv"))
        for _ in range(16):
            time.sleep(.5)
            if prop(dev, ".Device.Wireless", "LastScan") != last:
                break
    except dbus.DBusException:
        pass  # NetworkManager can rate-limit scans. Keep its cached results.
    networks = {}
    for ap in wireless.GetAllAccessPoints():
        try:
            name = bytes(prop(ap, ".AccessPoint", "Ssid")).decode("utf-8", "replace")
            level = int(prop(ap, ".AccessPoint", "Strength"))
            if name and name != AP:
                networks[name] = max(level, networks.get(name, 0))
        except dbus.DBusException:
            continue
    return sorted(networks.items(), key=lambda x: -x[1])[:100]


def temporary(name, password, hotspot=False, hidden=False):
    uid = AP_ID if hotspot else str(uuid.uuid4())
    data = {
        "connection": {"type": WIFI, "id": AP if hotspot else "Frame-" + uid[:8],
                       "uuid": uid, "interface-name": IFACE, "autoconnect": dbus.Boolean(False)},
        WIFI: {"mode": "ap" if hotspot else "infrastructure",
               "ssid": dbus.ByteArray(name.encode())},
        WIFI + "-security": {"key-mgmt": "wpa-psk", "psk": password},
        "ipv4": {"method": "auto", "may-fail": dbus.Boolean(False)},
        "ipv6": {"method": "disabled" if hotspot else "auto"}}
    if hotspot:
        data[WIFI].update({"band": "bg", "ap-isolation": dbus.Int32(1)})
        addr = dbus.Dictionary({"address": "192.168.4.1", "prefix": dbus.UInt32(24)}, signature="sv")
        data["ipv4"].update({"method": "shared", "address-data": dbus.Array([addr], signature="a{sv}")})
    elif hidden:
        data[WIFI]["hidden"] = dbus.Boolean(True)
    settings = dbus.Dictionary({k: dbus.Dictionary(v, signature="sv") for k, v in data.items()},
                               signature="sa{sv}")
    path = iface(BASE + "/Settings", ".Settings").AddConnectionUnsaved(settings)
    return uid, iface(path, ".Settings.Connection")


def up(uid):
    nm("connection", "up", "uuid", uid, "ifname", IFACE, wait=40)
    if active()[0] != uid:
        raise RuntimeError("activation failed")


def drop_ap():
    for path in iface(BASE + "/Settings", ".Settings").ListConnections():
        con = iface(path, ".Settings.Connection")
        if con.GetSettings()["connection"]["uuid"] == AP_ID:
            con.Delete()
            break


def guard(enabled):
    # NetworkManager shared mode supplies DHCP. Never bridge clients into the LAN.
    table = ["nft", "list", "table", "inet", "frame_setup"]
    exists = subprocess.run(table, capture_output=True, timeout=5).returncode == 0
    if enabled and exists:
        # Upgrade an already running setup hotspot from 0.3.0 without disconnecting clients.
        if subprocess.run(["nft", "list", "chain", "inet", "frame_setup", "dashboard"],
                          capture_output=True, timeout=5).returncode == 0:
            return
    if enabled:
        subprocess.run(["nft", "-f", "-"], input=("delete table inet frame_setup\n" if exists else "") + """
table inet frame_setup {
 chain dashboard {
  type nat hook prerouting priority dstnat; policy accept;
  iifname "wlan0" ip daddr 192.168.4.1 tcp dport 80 redirect to :8080
 }
 chain isolate {
  type filter hook forward priority -20; policy accept;
  iifname "wlan0" drop
  oifname "wlan0" drop
 }
}
""", text=True, timeout=5, check=True)
    elif not enabled and exists:
        subprocess.run(["nft", "delete", "table", "inet", "frame_setup"], timeout=5, check=True)


def validate(cmd):
    if not isinstance(cmd, dict) or cmd.get("action") not in (
            "status", "scan", "connect", "hotspot"):
        raise ValueError("Unbekannte Aktion")
    action = cmd["action"]
    if action == "connect":
        name = cmd.get("ssid", "")
        if (not isinstance(name, str) or not 1 <= len(name.encode()) <= 32
                or re.search(r"[\x00-\x1f]", name) or name == AP):
            raise ValueError("Ungültiger WLAN-Name")
        key = cmd.get("password", "")
        minimum = 8
        if not isinstance(key, str) or not re.fullmatch(r"[ -~]{%d,63}" % minimum, key):
            raise ValueError(f"Passwort mit {minimum} bis 63 druckbaren ASCII-Zeichen erforderlich")


def keep_active(uid):
    # Only prune after a verified, persistent connection on this adapter.
    if not uid or uid == AP_ID:
        return False
    saved = profiles()
    if uid not in saved or prop(saved[uid][2], ".Settings.Connection", "Unsaved"):
        return False
    for other, (_, profile, _) in saved.items():
        if other != uid and other != AP_ID:
            if active()[0] != uid:
                return False
            profile.Delete()
    return True


class Controller:
    def __init__(self):
        self.deadline = CLOCK() + 60
        self.networks = []
        self.message = ""
        self.retry = CLOCK() + 300
        self.guarded = None
        self.checked = None

    def status(self):
        uid, name, signal = active()
        addresses = nm("-e", "no", "-g", "IP4.ADDRESS", "device", "show", IFACE).splitlines()
        return dict(hotspot=uid == AP_ID, ssid=name, signal=signal, uuid=uid,
                    ip=[s.split("/")[0] for s in addresses],
                    addresses=subprocess.check_output(["hostname", "-I"], text=True).split(),
                    networks=self.networks, message=self.message)

    def hotspot(self):
        drop_ap()
        nm("radio", "wifi", "on")
        guard(True)
        self.guarded = True
        uid, con = temporary(AP, KEY.read_text().rstrip("\n"), hotspot=True)
        try:
            up(uid)
        except Exception:
            con.Delete()
            raise
        self.retry = CLOCK() + 300

    def search(self):
        try:
            self.networks = scan()
        except Exception:
            logging.warning("Scan unavailable")

    def tick(self):
        uid = active()[0]
        if uid and uid != AP_ID and uid != self.checked:
            self.clean(uid)
        if uid:
            if self.guarded != (uid == AP_ID):
                guard(uid == AP_ID)
                self.guarded = uid == AP_ID
            self.deadline = CLOCK() + 60
            if uid == AP_ID and CLOCK() >= self.retry:
                self.retry = CLOCK() + 300
                saved = profiles()
                if saved and not subprocess.check_output(
                        ["iw", "dev", IFACE, "station", "dump"], timeout=4).strip():
                    drop_ap()
                    self.search()
                    visible = dict(self.networks)
                    for key, (name, _, _) in saved.items():
                        if name in visible:
                            try:
                                up(key)
                                return
                            except Exception:
                                break
                    if not active()[0]:
                        self.hotspot()
            return
        if CLOCK() >= self.deadline:
            self.deadline = CLOCK() + 15
            nm("radio", "wifi", "on")
            self.search()
            if not active()[0]:
                self.hotspot()

    def clean(self, uid):
        self.checked = None
        try:
            if keep_active(uid):
                self.checked = uid
        except Exception as error:
            logging.warning("Profile cleanup deferred (%s)", type(error).__name__)

    def join(self, cmd):
        uid, con = temporary(cmd["ssid"], cmd["password"], hidden=bool(cmd.get("hidden")))
        try:
            up(uid)
            settings = con.GetSettings()
            settings["connection"]["autoconnect"] = dbus.Boolean(True)
            settings["connection"]["autoconnect-priority"] = dbus.Int32(20)
            settings[WIFI + "-security"]["psk"] = cmd["password"]
            con.Update(settings)  # GetSettings omits secrets. Supply the verified PSK again.
        except Exception:
            con.Delete()
            raise

        self.clean(uid)

    def execute(self, cmd):
        action = cmd["action"]
        previous = active()[0]
        self.message = ""
        try:
            if action == "scan":
                if previous == AP_ID:
                    drop_ap()
                self.search()
                if previous == AP_ID:
                    self.hotspot()
                self.message = "Netzliste aktualisiert."
            elif action == "hotspot":
                if previous != AP_ID:
                    self.search()
                    self.hotspot()
            else:
                if previous == AP_ID:
                    drop_ap()
                    self.search()
                self.join(cmd)
                self.message = "WLAN verbunden."
            self.deadline = CLOCK() + 60
        except Exception as error:
            logging.warning("Wi-Fi action failed: %s (%s)", action, type(error).__name__)
            self.message = "Aktion fehlgeschlagen. WLAN-Name, Passwort und Empfang prüfen."
            self.deadline = CLOCK()
            if action == "connect" and previous and previous != AP_ID:
                try:
                    up(previous)
                    self.deadline = CLOCK() + 60
                    return
                except Exception:
                    pass
            self.hotspot()


def serve():
    controller = Controller()
    SOCK.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(SOCK))
        SOCK.chmod(0o660)
        server.listen(5)
        server.settimeout(1)
        next_tick = 0
        while True:
            if CLOCK() >= next_tick:
                next_tick = CLOCK() + 3
                try:
                    controller.tick()
                except Exception as error:
                    logging.warning("Wi-Fi check failed (%s)", type(error).__name__)
            try:
                client, _ = server.accept()
            except socket.timeout:
                continue
            with client:
                client.settimeout(3)
                try:
                    packet = client.makefile("rb").readline(4097)
                    if len(packet) > 4096:
                        raise ValueError("Anfrage zu groß")
                    cmd = json.loads(packet)
                    validate(cmd)
                    result = controller.status() if cmd["action"] == "status" else {"accepted": True}
                    client.sendall(json.dumps(result).encode() + b"\n")
                except Exception as error:
                    message = str(error) if type(error) is ValueError else "WLAN-Dienst nicht bereit"
                    try:
                        client.sendall(json.dumps({"error": message}).encode() + b"\n")
                    except OSError:
                        pass
                    continue
            if cmd["action"] != "status":
                time.sleep(2)
                try:
                    controller.execute(cmd)
                except Exception as error:
                    logging.warning("Recovery failed (%s)", type(error).__name__)


if __name__ == "__main__":
    import sys
    BUS = dbus.SystemBus()
    if sys.argv[1:] == ["--check"]:
        Controller().status()
        print("NetworkManager und wlan0 erreichbar.")
    else:
        serve()
