"""Network transitions with an isolated fake NetworkManager. No radio changes."""
import unittest
from unittest.mock import patch, Mock

from deploy import wifi as w
from deploy.wifi import guard as apply_guard


class WifiTests(unittest.TestCase):
    def setUp(self):
        for name in ("active", "CLOCK", "guard", "scan", "profiles", "drop_ap", "nm", "up", "temporary"):
            p = patch.object(w, name)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        self.profiles.return_value = {}
        self.CLOCK.return_value = 0
        self.active.return_value = ("", "", None)
        self.controller = w.Controller()
        self.hotspot = self.controller.hotspot = Mock()
        self.join = {"action": "connect", "ssid": "WLAN", "password": "test-key-only"}

    def test_deadline(self):
        self.CLOCK.return_value = 59
        self.controller.tick()
        self.hotspot.assert_not_called()
        self.CLOCK.return_value = 60
        self.controller.tick()
        self.hotspot.assert_called_once()

    def test_connected_and_lost(self):
        self.active.return_value = ("known", "Test", 70)
        self.CLOCK.return_value = 90
        self.controller.tick()
        self.active.return_value = ("", "", None)
        self.CLOCK.return_value = 140
        self.controller.tick()
        self.hotspot.assert_not_called()
        self.CLOCK.return_value = 151
        self.controller.tick()
        self.hotspot.assert_called_once()

    def test_wrong_password(self):
        self.active.return_value = (w.AP_ID, w.AP, None)
        trial = Mock()
        self.temporary.return_value = ("trial", trial)
        self.up.side_effect = RuntimeError("no")
        self.controller.execute(self.join)
        trial.Delete.assert_called_once()
        trial.Update.assert_not_called()
        self.hotspot.assert_called_once()
        self.assertNotIn(self.join["password"], self.controller.message)

    def test_verified_profile_saved(self):
        trial = Mock()
        trial.GetSettings.return_value = {"connection": {}, w.WIFI+"-security": {}}
        self.temporary.return_value = ("trial", trial)
        self.controller.execute(self.join)
        self.up.assert_called_once_with("trial")
        trial.Update.assert_called_once()
        self.hotspot.assert_not_called()

    def test_scan_returns_to_ap(self):
        self.active.return_value = (w.AP_ID, w.AP, None)
        self.scan.return_value = [("Test", 55)]
        self.controller.execute({"action":"scan"})
        self.drop_ap.assert_called_once()
        self.hotspot.assert_called_once()
        self.assertEqual(self.controller.networks, [("Test", 55)])

    def test_busy_ap_never_retries(self):
        self.active.return_value = (w.AP_ID, w.AP, None)
        self.CLOCK.return_value = 360
        self.profiles.return_value = {"test": ("Test", None)}
        with patch.object(w.subprocess, "check_output", return_value=b"Station"):
            self.controller.tick()
        self.drop_ap.assert_not_called()

    def test_reject_invalid(self):
        self.profiles.return_value = {}
        for command in [{"action":"key","password":"short"}, {"action":"forget","uuid":"ethernet"},
                        {"action":"unknown"}, dict(self.join,ssid="a"*33), dict(self.join,password="")]:
            with self.assertRaises(ValueError):
                w.validate(command)

    def test_status_is_secret_free(self):
        self.active.return_value = (w.AP_ID, w.AP, None)
        self.nm.return_value = "192.168.4.1/24"
        self.profiles.return_value = {"abc": ("Test", Mock())}
        with patch.object(w.subprocess, "check_output", return_value="192.168.4.1 "):
            data = self.controller.status()
        self.assertTrue(data["hotspot"])
        self.assertEqual(data["ip"], ["192.168.4.1"])
        self.assertNotIn("saved", data)

    def test_only_active_saved_network_survives(self):
        old, new = Mock(), Mock()
        self.profiles.return_value = {"old": ("Old", old, "/old"), "new": ("New", new, "/new")}
        self.active.return_value = ("new", "New", 80)
        with patch.object(w, "prop", return_value=True):
            self.controller.tick()
            old.Delete.assert_not_called()
        with patch.object(w, "prop", return_value=False):
            self.controller.tick()
            self.controller.tick()
        old.Delete.assert_called_once()
        new.Delete.assert_not_called()

    def test_failed_switch_restores_previous(self):
        old, trial = Mock(), Mock()
        self.profiles.return_value = {"old": ("Old", old, "/old")}
        self.active.return_value = ("old", "Old", 60)
        self.temporary.return_value = ("trial", trial)
        self.up.side_effect = [RuntimeError(), None]
        self.controller.execute(self.join)
        self.up.assert_called_with("old")
        old.Delete.assert_not_called()
        trial.Delete.assert_called_once()
        self.hotspot.assert_not_called()

    def test_removed_actions(self):
        self.profiles.return_value = {"old": ("Test", Mock())}
        for action in ("use", "forget", "key"):
            with self.assertRaises(ValueError):
                w.validate(dict(self.join, action=action, uuid="old"))

    def test_setup_http_redirect(self):
        with patch.object(w.subprocess, "run") as call:
            call.return_value.returncode = 1
            apply_guard(True)
            rules = call.call_args.kwargs["input"]
            self.assertIn('iifname "wlan0" ip daddr 192.168.4.1 tcp dport 80 redirect to :8080', rules)
            self.assertIn('iifname "wlan0" drop', rules)
            call.return_value.returncode = 0
            apply_guard(False)
            self.assertEqual(call.call_args.args[0], ["nft","delete","table","inet","frame_setup"])
