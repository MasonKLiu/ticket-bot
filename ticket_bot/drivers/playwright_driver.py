from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from ..models import TaskConfig
from .base import BrowserDriver


def is_playwright_installed() -> bool:
    return importlib.util.find_spec("playwright") is not None


class PlaywrightDriver(BrowserDriver):
    """Real Chromium browser driver powered by Playwright (human-in-the-loop friendly)."""

    name = "playwright"

    def __init__(self, config: TaskConfig) -> None:
        if not is_playwright_installed():
            raise RuntimeError(
                "尚未安裝 Playwright。請執行：\n"
                "  pip install playwright\n"
                "  playwright install chromium"
            )
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser: Any = None
        if config.user_data_dir:
            profile_dir = Path(config.user_data_dir).expanduser().resolve()
            profile_dir.mkdir(parents=True, exist_ok=True)
            self._context = self._pw.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=config.headless,
            )
            self._page = self._context.pages[0] if self._context.pages else self._context.new_page()
        else:
            self._browser = self._pw.chromium.launch(headless=config.headless)
            self._context = self._browser.new_context()
            self._page = self._context.new_page()

        self._page.set_default_timeout(10000)

    @property
    def current_url(self) -> str:
        return self._page.url

    def goto(self, url: str) -> None:
        self._page.goto(url, wait_until="domcontentloaded")

    def reload(self) -> None:
        self._page.reload(wait_until="domcontentloaded")

    def is_visible(self, selector: str) -> bool:
        if not selector.strip():
            return False
        try:
            locator = self._page.locator(selector).first
            return locator.is_visible(timeout=500)
        except Exception:
            return False

    def get_text(self, selector: str) -> str:
        if not selector.strip():
            return ""
        try:
            return self._page.locator(selector).first.inner_text(timeout=1500).strip()
        except Exception:
            return ""

    def get_html(self) -> str:
        return self._page.content()

    def fill(self, selector: str, value: str) -> None:
        if selector.strip():
            self._page.locator(selector).first.fill(value)

    def select_option(self, selector: str, value: str) -> None:
        if selector.strip():
            self._page.locator(selector).first.select_option(value=value)

    def check(self, selector: str, checked: bool = True) -> None:
        if selector.strip():
            locator = self._page.locator(selector).first
            if checked:
                locator.check()
            else:
                locator.uncheck()

    def click(self, selector: str) -> None:
        if selector.strip():
            self._page.locator(selector).first.click()

    def close(self) -> None:
        try:
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
        finally:
            self._pw.stop()
