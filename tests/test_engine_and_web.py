from __future__ import annotations

import json
import threading
import time
import unittest
import urllib.request

from ticket_bot.engine import TicketBotEngine
from ticket_bot.mock_server import MockTicketingServer
from ticket_bot.models import BotState, TaskConfig, TicketPreferences
from ticket_bot.web_ui import WebControlPanel


def _http_json(url: str, method: str = "GET", payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


class TestEngineAndWebPanel(unittest.TestCase):
    def test_end_to_end_countdown_to_human_captcha_to_order_complete(self) -> None:
        server = MockTicketingServer(host="127.0.0.1", port=0, mode="countdown")
        server.start()
        try:
            cfg = TaskConfig(
                task_name="E2E Test",
                adapter="mock_site",
                target_url=server.url,
                driver="mock_http",
                poll_interval_ms=500,
                max_wait_seconds=15,
                preferences=TicketPreferences(
                    preferred_zones=["VIP 特區", "A 區搖滾站席"],
                    quantity=2,
                    buyer_name="測試員",
                    buyer_email="tester@example.com",
                    buyer_phone="0900111222",
                    agree_terms=True,
                ),
            )
            engine = TicketBotEngine(cfg)
            self.assertTrue(engine.start_async())

            # Wait briefly while polling in countdown mode, then open ticket sales
            time.sleep(0.3)
            with server.state.lock:
                server.state.mode = "open"

            # Wait until engine pauses at WAITING_FOR_HUMAN (CAPTCHA)
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline and engine.state != BotState.WAITING_FOR_HUMAN:
                time.sleep(0.1)

            self.assertEqual(engine.state, BotState.WAITING_FOR_HUMAN)
            self.assertIsNotNone(engine.checkpoint)
            assert engine.checkpoint is not None
            self.assertEqual(engine.checkpoint.checkpoint_type.value, "captcha")

            # Simulate human entering the CAPTCHA shown on the mock site
            with server.state.lock:
                real_code = server.state.captcha_code
            self.assertTrue(engine.resume_from_human({"captcha": real_code}))

            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline and engine.state not in (
                BotState.COMPLETED,
                BotState.FAILED,
                BotState.STOPPED,
            ):
                time.sleep(0.1)

            self.assertEqual(engine.state, BotState.COMPLETED)
            self.assertIsNotNone(engine.last_result)
            assert engine.last_result is not None
            self.assertTrue(engine.last_result.success)
            self.assertEqual(engine.last_result.selected_zone, "VIP 特區")
            self.assertTrue(engine.last_result.order_reference.startswith("ORD-"))

            # Verify VIP zone inventory decreased from 4 to 2
            vip_zone = next(z for z in server.state.zones if z.name == "VIP 特區")
            self.assertEqual(vip_zone.remaining, 2)
        finally:
            server.stop()

    def test_stop_during_human_checkpoint(self) -> None:
        server = MockTicketingServer(host="127.0.0.1", port=0, mode="open")
        server.start()
        try:
            cfg = TaskConfig(
                adapter="mock_site",
                target_url=server.url,
                driver="mock_http",
                poll_interval_ms=500,
                preferences=TicketPreferences(preferred_zones=["B 區看台"], quantity=1),
            )
            engine = TicketBotEngine(cfg)
            engine.start_async()

            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and engine.state != BotState.WAITING_FOR_HUMAN:
                time.sleep(0.05)

            self.assertEqual(engine.state, BotState.WAITING_FOR_HUMAN)
            engine.stop()

            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and engine.state != BotState.STOPPED:
                time.sleep(0.05)
            self.assertEqual(engine.state, BotState.STOPPED)
        finally:
            server.stop()

    def test_web_control_panel_api_flow(self) -> None:
        panel = WebControlPanel(host="127.0.0.1", port=0, start_mock_server=True, mock_port=0)
        panel.start()
        try:
            # Verify dashboard HTML loads
            with urllib.request.urlopen(panel.url, timeout=10) as resp:
                html_body = resp.read().decode("utf-8")
            self.assertIn("Ticket Bot 控制面板", html_body)

            # Verify config API
            cfg_resp = _http_json(f"{panel.url}api/config")
            self.assertIn("config", cfg_resp)
            self.assertIsNotNone(cfg_resp["mock_url"])

            # Start task via API
            start_resp = _http_json(f"{panel.url}api/start", method="POST", payload={})
            self.assertTrue(start_resp["ok"])

            # Wait for human handoff state
            deadline = time.monotonic() + 8.0
            status_resp = {}
            while time.monotonic() < deadline:
                status_resp = _http_json(f"{panel.url}api/status")
                if status_resp["status"]["state"] == "waiting_for_human":
                    break
                time.sleep(0.1)
            self.assertEqual(status_resp["status"]["state"], "waiting_for_human")

            # Resume via API with valid mock captcha
            assert panel.mock_server is not None
            with panel.mock_server.state.lock:
                code = panel.mock_server.state.captcha_code
            resume_resp = _http_json(f"{panel.url}api/resume", method="POST", payload={"captcha": code})
            self.assertTrue(resume_resp["ok"])

            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                status_resp = _http_json(f"{panel.url}api/status")
                if status_resp["status"]["state"] == "completed":
                    break
                time.sleep(0.1)
            self.assertEqual(status_resp["status"]["state"], "completed")
            self.assertTrue(status_resp["status"]["last_result"]["order_reference"].startswith("ORD-"))
        finally:
            panel.stop()


if __name__ == "__main__":
    unittest.main()
