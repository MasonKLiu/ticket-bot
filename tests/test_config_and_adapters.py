from __future__ import annotations

import unittest
from pathlib import Path

from ticket_bot.adapters import GenericCssAdapter, get_adapter, list_adapters, register_adapter
from ticket_bot.adapters.base import SiteAdapter
from ticket_bot.config import load_config
from ticket_bot.drivers.base import BrowserDriver
from ticket_bot.models import CheckpointInfo, CheckpointType, SaleStatus, TaskConfig, TicketPreferences


class _FakeDriver(BrowserDriver):
    name = "fake"

    def __init__(self, visible: set[str] | None = None) -> None:
        self._visible = visible or set()
        self._url = "https://example.test/tickets"
        self.actions: list[tuple[str, str, str]] = []

    @property
    def current_url(self) -> str:
        return self._url

    def goto(self, url: str) -> None:
        self._url = url

    def reload(self) -> None:
        pass

    def is_visible(self, selector: str) -> bool:
        return any(part.strip() in self._visible for part in selector.split(","))

    def get_text(self, selector: str) -> str:
        return "ORD-TEST99" if selector == "#order-ref" else ""

    def get_html(self) -> str:
        return ""

    def fill(self, selector: str, value: str) -> None:
        self.actions.append(("fill", selector, value))

    def select_option(self, selector: str, value: str) -> None:
        self.actions.append(("select", selector, value))

    def check(self, selector: str, checked: bool = True) -> None:
        self.actions.append(("check", selector, str(checked)))

    def click(self, selector: str) -> None:
        self.actions.append(("click", selector, ""))

    def close(self) -> None:
        pass


class TestConfigAndAdapters(unittest.TestCase):
    def test_example_config_is_valid(self) -> None:
        cfg_path = Path(__file__).resolve().parent.parent / "config.example.json"
        cfg = load_config(cfg_path)
        self.assertEqual(cfg.validate(), [])
        self.assertEqual(cfg.adapter, "mock_site")

    def test_config_validation_rejects_unsafe_poll_interval_and_bad_url(self) -> None:
        cfg = TaskConfig(
            target_url="ftp://invalid",
            poll_interval_ms=100,
            sale_start_time="not-a-date",
            preferences=TicketPreferences(quantity=20),
        )
        errors = cfg.validate()
        self.assertGreaterEqual(len(errors), 4)

    def test_adapter_registry_and_custom_registration(self) -> None:
        names = {a["name"] for a in list_adapters()}
        self.assertIn("mock_site", names)
        self.assertIn("generic_css", names)

        class DummyAdapter(SiteAdapter):
            name = "dummy_test_adapter"
            description = "Dummy"

            def check_sale_status(self, driver: BrowserDriver) -> SaleStatus:
                return SaleStatus(True)

            def select_tickets(self, driver: BrowserDriver, prefs: TicketPreferences) -> str:
                return "A"

            def fill_buyer_form(self, driver: BrowserDriver, prefs: TicketPreferences) -> None:
                pass

            def detect_human_checkpoint(self, driver: BrowserDriver) -> CheckpointInfo | None:
                return None

            def submit_order(self, driver: BrowserDriver) -> str:
                return "ORD-1"

        register_adapter(DummyAdapter)
        adapter = get_adapter("dummy_test_adapter", TaskConfig(adapter="dummy_test_adapter"))
        self.assertIsInstance(adapter, DummyAdapter)

    def test_generic_css_adapter_detects_captcha_and_payment_checkpoints(self) -> None:
        cfg = TaskConfig(
            adapter="generic_css",
            selectors={
                "zone_select": "#zone",
                "captcha_indicator": ".g-recaptcha, #captcha-box",
                "payment_indicator": "#payment-section",
            },
        )
        adapter = GenericCssAdapter(cfg)

        captcha_cp = adapter.detect_human_checkpoint(_FakeDriver({".g-recaptcha"}))
        self.assertIsNotNone(captcha_cp)
        assert captcha_cp is not None
        self.assertEqual(captcha_cp.checkpoint_type, CheckpointType.CAPTCHA)

        pay_cp = adapter.detect_human_checkpoint(_FakeDriver({"#payment-section"}))
        self.assertIsNotNone(pay_cp)
        assert pay_cp is not None
        self.assertEqual(pay_cp.checkpoint_type, CheckpointType.PAYMENT)


if __name__ == "__main__":
    unittest.main()
