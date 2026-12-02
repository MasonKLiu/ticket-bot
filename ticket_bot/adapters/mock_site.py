from __future__ import annotations

import re

from ..drivers.base import BrowserDriver
from ..drivers.mock_driver import MockHttpDriver
from ..models import CheckpointInfo, CheckpointType, SaleStatus, TicketPreferences
from .base import SiteAdapter


class MockSiteAdapter(SiteAdapter):
    """Adapter for the built-in local Mock Ticketing Server."""

    name = "mock_site"
    description = "內建本機模擬售票網站（支援開賣/售完切換、庫存扣減、人工驗證碼暫停流程）"

    def check_sale_status(self, driver: BrowserDriver) -> SaleStatus:
        if isinstance(driver, MockHttpDriver):
            state = driver.get_json("/api/state")
            mode = state.get("mode", "countdown")
            if mode == "countdown":
                return SaleStatus(False, "活動尚未開賣（倒數中）")
            if mode == "sold_out":
                return SaleStatus(False, "目前所有票區已售完，等待釋票")
            zones = [z["name"] for z in state.get("zones", []) if z.get("remaining", 0) > 0]
            if not zones:
                return SaleStatus(False, "所有票區庫存為 0")
            return SaleStatus(True, f"已開賣，尚有 {len(zones)} 個票區可選", available_zones=zones)

        # Playwright path
        if driver.is_visible("#countdown-banner"):
            return SaleStatus(False, "活動尚未開賣（倒數中）")
        if driver.is_visible("#sold-out-banner"):
            return SaleStatus(False, "目前所有票區已售完，等待釋票")
        if driver.is_visible("#booking-form"):
            return SaleStatus(True, "已偵測到購票表單")
        return SaleStatus(False, "等待購票表單載入")

    def select_tickets(self, driver: BrowserDriver, prefs: TicketPreferences) -> str:
        available_zones: list[str] = []
        if isinstance(driver, MockHttpDriver):
            state = driver.get_json("/api/state")
            available_zones = [
                z["name"] for z in state.get("zones", []) if z.get("remaining", 0) >= prefs.quantity
            ]
        else:
            html = driver.get_html()
            available_zones = re.findall(r'<option value="([^"]+)"[^>]*data-available="true"', html)

        chosen = ""
        for preferred in prefs.preferred_zones:
            for avail in available_zones:
                if preferred.lower() in avail.lower():
                    chosen = avail
                    break
            if chosen:
                break
        if not chosen and available_zones:
            chosen = available_zones[0]
        if not chosen:
            raise RuntimeError("沒有符合張數需求的可用票區")

        driver.select_option("#zone-select", chosen)
        driver.select_option("#qty-select", str(prefs.quantity))
        return chosen

    def fill_buyer_form(self, driver: BrowserDriver, prefs: TicketPreferences) -> None:
        if prefs.buyer_name:
            driver.fill("#buyer-name", prefs.buyer_name)
        if prefs.buyer_email:
            driver.fill("#buyer-email", prefs.buyer_email)
        if prefs.buyer_phone:
            driver.fill("#buyer-phone", prefs.buyer_phone)
        if prefs.agree_terms:
            driver.check("#agree-terms", True)

    def detect_human_checkpoint(self, driver: BrowserDriver) -> CheckpointInfo | None:
        if driver.is_visible("#order-confirmation"):
            return None
        if driver.is_visible("#captcha-box"):
            hint = driver.get_text("#captcha-hint") or "請在頁面查看驗證碼並由人工輸入後繼續。"
            return CheckpointInfo(
                checkpoint_type=CheckpointType.CAPTCHA,
                message=f"偵測到人工驗證碼（絕不自動繞過）：{hint}",
                url=driver.current_url,
            )
        if driver.is_visible("#payment-section"):
            return CheckpointInfo(
                checkpoint_type=CheckpointType.PAYMENT,
                message="已進入付款確認步驟，請由人工確認金額並完成付款。",
                url=driver.current_url,
            )
        return None

    def apply_human_input(
        self,
        driver: BrowserDriver,
        checkpoint: CheckpointInfo,
        payload: dict[str, str],
    ) -> None:
        captcha_value = payload.get("captcha", "").strip()
        if checkpoint.checkpoint_type == CheckpointType.CAPTCHA and captcha_value:
            driver.fill("#captcha-input", captcha_value)

    def submit_order(self, driver: BrowserDriver) -> str:
        if isinstance(driver, MockHttpDriver):
            vals = driver.form_values
            html = driver.post_form(
                "/order",
                {
                    "zone": vals.get("zone-select", ""),
                    "quantity": vals.get("qty-select", "1"),
                    "buyer_name": vals.get("buyer-name", ""),
                    "buyer_email": vals.get("buyer-email", ""),
                    "buyer_phone": vals.get("buyer-phone", ""),
                    "agree_terms": "on" if vals.get("agree-terms", "true") == "true" else "",
                    "captcha": vals.get("captcha-input", ""),
                },
            )
            m = re.search(r'id="order-ref"[^>]*>([^<]+)<', html)
            return m.group(1).strip() if m else ""

        driver.click("#submit-order")
        if driver.is_visible("#order-ref"):
            return driver.get_text("#order-ref")
        return ""
