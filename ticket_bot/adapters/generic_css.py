from __future__ import annotations

from ..drivers.base import BrowserDriver
from ..models import CheckpointInfo, CheckpointType, SaleStatus, TicketPreferences
from .base import SiteAdapter


class GenericCssAdapter(SiteAdapter):
    """Config-driven adapter using CSS selectors from TaskConfig.selectors."""

    name = "generic_css"
    description = "通用 CSS 選擇器 Adapter（透過設定檔自訂欄位與按鈕選擇器，自動偵測登入/驗證碼/付款並暫停）"

    def _sel(self, key: str, default: str = "") -> str:
        return self.config.selectors.get(key, default).strip()

    def check_sale_status(self, driver: BrowserDriver) -> SaleStatus:
        not_open = self._sel("not_open_indicator")
        if not_open and driver.is_visible(not_open):
            return SaleStatus(False, "頁面顯示尚未開賣")

        sold_out = self._sel("sold_out_indicator")
        if sold_out and driver.is_visible(sold_out):
            return SaleStatus(False, "頁面顯示已售完")

        zone_sel = self._sel("zone_select")
        submit_sel = self._sel("submit_button")
        if (zone_sel and driver.is_visible(zone_sel)) or (submit_sel and driver.is_visible(submit_sel)):
            return SaleStatus(True, "已偵測到可操作購票元件")
        return SaleStatus(False, "尚未偵測到購票表單元件")

    def select_tickets(self, driver: BrowserDriver, prefs: TicketPreferences) -> str:
        zone_sel = self._sel("zone_select")
        qty_sel = self._sel("quantity_select")
        chosen = prefs.preferred_zones[0] if prefs.preferred_zones else "預設票區"
        if zone_sel and prefs.preferred_zones:
            last_err: Exception | None = None
            for zone in prefs.preferred_zones:
                try:
                    driver.select_option(zone_sel, zone)
                    chosen = zone
                    last_err = None
                    break
                except Exception as exc:
                    last_err = exc
            if last_err is not None:
                raise RuntimeError(f"無法選擇任何偏好票區：{last_err}")
        if qty_sel:
            driver.select_option(qty_sel, str(prefs.quantity))
        return chosen

    def fill_buyer_form(self, driver: BrowserDriver, prefs: TicketPreferences) -> None:
        if prefs.buyer_name and self._sel("buyer_name_input"):
            driver.fill(self._sel("buyer_name_input"), prefs.buyer_name)
        if prefs.buyer_email and self._sel("buyer_email_input"):
            driver.fill(self._sel("buyer_email_input"), prefs.buyer_email)
        if prefs.buyer_phone and self._sel("buyer_phone_input"):
            driver.fill(self._sel("buyer_phone_input"), prefs.buyer_phone)
        if prefs.agree_terms and self._sel("agree_checkbox"):
            driver.check(self._sel("agree_checkbox"), True)

    def detect_human_checkpoint(self, driver: BrowserDriver) -> CheckpointInfo | None:
        login_sel = self._sel("login_indicator", "form[action*='login'], #login-required")
        if login_sel and driver.is_visible(login_sel):
            return CheckpointInfo(
                checkpoint_type=CheckpointType.LOGIN,
                message="偵測到登入畫面，請在瀏覽器完成登入後點擊「繼續」。",
                url=driver.current_url,
            )

        captcha_sel = self._sel(
            "captcha_indicator",
            "#captcha-box, .g-recaptcha, .h-captcha, iframe[src*='turnstile']",
        )
        if captcha_sel and driver.is_visible(captcha_sel):
            return CheckpointInfo(
                checkpoint_type=CheckpointType.CAPTCHA,
                message="偵測到驗證碼或人機驗證，請在瀏覽器手動完成後點擊「繼續」。",
                url=driver.current_url,
            )

        payment_sel = self._sel("payment_indicator", "#payment-section, .checkout-payment")
        if payment_sel and driver.is_visible(payment_sel):
            return CheckpointInfo(
                checkpoint_type=CheckpointType.PAYMENT,
                message="偵測到結帳／付款畫面，請由人工確認並完成付款。",
                url=driver.current_url,
            )
        return None

    def submit_order(self, driver: BrowserDriver) -> str:
        submit_sel = self._sel("submit_button")
        if submit_sel and driver.is_visible(submit_sel):
            driver.click(submit_sel)
        order_sel = self._sel("order_ref_selector")
        if order_sel and driver.is_visible(order_sel):
            return driver.get_text(order_sel)
        return ""
