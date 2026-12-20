"""Unit tests for pure/mockable MonitorLink logic (no DXGI, drivers, or real input)."""

import socket
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Allow pure-Python helper tests to run when GUI dependencies are absent.
try:
    import PyQt6.QtCore  # noqa: F401
except ModuleNotFoundError:
    qt_pkg = sys.modules.setdefault("PyQt6", types.ModuleType("PyQt6"))
    qt_core = types.ModuleType("PyQt6.QtCore")
    qt_core.QObject = object
    qt_core.pyqtSignal = lambda *args, **kwargs: None
    qt_pkg.QtCore = qt_core
    sys.modules["PyQt6.QtCore"] = qt_core

from core import discovery, input_handler


class DiscoveryHelpersTests(unittest.TestCase):
    def test_is_opposite_role_complementary_pairs(self):
        for host in discovery.HOST_ROLES:
            for client in discovery.CLIENT_ROLES:
                self.assertTrue(discovery.is_opposite_role(host, client), (host, client))
                self.assertTrue(discovery.is_opposite_role(client, host), (client, host))

    def test_is_opposite_role_same_or_unknown(self):
        self.assertFalse(discovery.is_opposite_role("pc", "host"))
        self.assertFalse(discovery.is_opposite_role("laptop", "receiver"))
        self.assertFalse(discovery.is_opposite_role("pc", "unknown"))
        self.assertFalse(discovery.is_opposite_role("both", "host"))

    def test_get_local_ip_addresses_filters_loopback_and_computes_broadcast(self):
        fake_addrs = {
            "Loopback": [
                types.SimpleNamespace(family=socket.AF_INET, address="127.0.0.1", netmask="255.0.0.0")
            ],
            "Ethernet 2": [
                types.SimpleNamespace(family=socket.AF_INET, address="192.168.10.5", netmask="255.255.255.0"),
                types.SimpleNamespace(family=socket.AF_INET6, address="fe80::1", netmask=None),
            ],
        }
        with patch.object(discovery.psutil, "net_if_addrs", return_value=fake_addrs):
            results = discovery.get_local_ip_addresses()

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["ip"], "192.168.10.5")
        self.assertEqual(results[0]["bcast"], "192.168.10.255")
        self.assertEqual(results[0]["type"], "Wired (Ethernet/USB)")

    def test_wireless_adapters_are_not_called_wired(self):
        for name in ("Wi-Fi", "wlan0", "Wireless LAN adapter"):
            self.assertFalse(discovery.is_wired_interface(name), name)
        for name in ("Ethernet 2", "Local Area Connection", "USB Network"):
            self.assertTrue(discovery.is_wired_interface(name), name)

    def test_get_local_ip_addresses_falls_back_to_loopback_when_empty(self):
        with patch.object(discovery.psutil, "net_if_addrs", return_value={}):
            results = discovery.get_local_ip_addresses()

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["ip"], "127.0.0.1")
        self.assertEqual(results[0]["type"], "Loopback")


class InputHandlerMockedTests(unittest.TestCase):
    def _mock_ctypes(self):
        fake_user32 = MagicMock()
        fake_user32.GetSystemMetrics.side_effect = lambda idx: 1920 if idx == 0 else 1080
        fake_windll = types.SimpleNamespace(user32=fake_user32)
        return fake_user32, fake_windll

    def test_send_mouse_move_with_monitor_rect(self):
        fake_user32, fake_windll = self._mock_ctypes()
        with patch.object(input_handler.ctypes, "windll", fake_windll, create=True):
            input_handler.InputHandler.send_mouse_move(0.5, 0.25, monitor_rect=(1920, 0, 3840, 1080))
        fake_user32.SetCursorPos.assert_called_once_with(2880, 270)

    def test_send_mouse_move_without_monitor_rect_uses_primary_metrics(self):
        fake_user32, fake_windll = self._mock_ctypes()
        with patch.object(input_handler.ctypes, "windll", fake_windll, create=True):
            input_handler.InputHandler.send_mouse_move(0.25, 0.5)
        fake_user32.SetCursorPos.assert_called_once_with(480, 540)

    def test_send_mouse_button_dispatches_known_button_only(self):
        fake_user32, fake_windll = self._mock_ctypes()
        with patch.object(input_handler.ctypes, "windll", fake_windll, create=True):
            input_handler.InputHandler.send_mouse_button("left", True)
            input_handler.InputHandler.send_mouse_button("invalid", True)
        self.assertEqual(fake_user32.SendInput.call_count, 1)

    def test_each_button_release_matches_its_press(self):
        # Windows gives every release flag twice the value of its press flag.
        for name in ("LEFT", "RIGHT", "MIDDLE"):
            press = getattr(input_handler, f"MOUSEEVENTF_{name}DOWN")
            self.assertEqual(getattr(input_handler, f"MOUSEEVENTF_{name}UP"), press * 2, name)

    def test_send_mouse_wheel_and_key_invoke_sendinput(self):
        fake_user32, fake_windll = self._mock_ctypes()
        with patch.object(input_handler.ctypes, "windll", fake_windll, create=True):
            input_handler.InputHandler.send_mouse_wheel(120)
            input_handler.InputHandler.send_key(0x41, True)
        self.assertEqual(fake_user32.SendInput.call_count, 2)


if __name__ == "__main__":
    unittest.main()
