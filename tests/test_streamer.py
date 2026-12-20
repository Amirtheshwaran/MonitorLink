"""Runs the real WebSocket server against a fake screen. No display or mouse is touched."""

import asyncio
import json
import socket
import sys
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FRAME = b"\xff\xd8 fake jpeg \xff\xd9"


class FakeScreen:
    quality = 75

    def __init__(self, **_):
        pass

    def capture_compressed_jpeg(self):
        return FRAME

    def release(self):
        pass


fake_capture = types.ModuleType("core.capture")
fake_capture.ScreenCapture = fake_capture.WindowCapture = FakeScreen

with patch.dict(sys.modules, {"core.capture": fake_capture}):
    from core import streamer

import websockets


class TrustedOriginTests(unittest.TestCase):
    def test_allows_native_receiver_and_own_page(self):
        self.assertTrue(streamer.is_trusted_origin(None, "192.168.1.20:8765"))
        self.assertTrue(streamer.is_trusted_origin("http://192.168.1.20:8765", "192.168.1.20:8765"))
        self.assertTrue(streamer.is_trusted_origin("http://localhost:8765", "localhost:8765"))
        self.assertTrue(streamer.is_trusted_origin("http://[fe80::1]:8765", "[fe80::1]:8765"))

    def test_refuses_other_websites(self):
        self.assertFalse(streamer.is_trusted_origin("https://evil.example", "127.0.0.1:8765"))
        self.assertFalse(streamer.is_trusted_origin("null", "127.0.0.1:8765"))

    def test_refuses_a_domain_pointed_at_this_machine(self):
        self.assertFalse(streamer.is_trusted_origin("http://evil.example:8765", "evil.example:8765"))


class HostStreamerTests(unittest.IsolatedAsyncioTestCase):
    def start_host(self, **options):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        host = streamer.HostStreamer(port=port, **options)
        host.capturer = FakeScreen()
        host.start()
        self.addCleanup(host.stop)
        deadline = time.time() + 10
        while time.time() < deadline:
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    return f"ws://127.0.0.1:{port}"
            time.sleep(0.05)
        self.fail("server did not start")

    async def test_streams_frames_to_the_native_receiver(self):
        url = self.start_host()
        async with websockets.connect(f"{url}/stream") as ws:
            self.assertEqual(await asyncio.wait_for(ws.recv(), 5), FRAME)

    async def test_refuses_a_stream_opened_by_another_website(self):
        url = self.start_host()
        with self.assertRaises(websockets.InvalidStatus) as refused:
            async with websockets.connect(f"{url}/stream", origin="https://evil.example"):
                pass
        self.assertEqual(refused.exception.response.status_code, 403)

    async def move_mouse(self, **options):
        url = self.start_host(**options)
        with patch.object(streamer.InputHandler, "send_mouse_move") as move:
            async with websockets.connect(f"{url}/control") as ws:
                await ws.send(json.dumps({"type": "mouse_move", "x": 0.5, "y": 0.5}))
                await ws.send(json.dumps({"type": "ping", "time": 1}))
                self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 5))["type"], "pong")
        return move

    async def test_ignores_the_mouse_unless_asked(self):
        (await self.move_mouse()).assert_not_called()
        (await self.move_mouse(allow_input=True)).assert_called_once_with(0.5, 0.5)


if __name__ == "__main__":
    unittest.main()
