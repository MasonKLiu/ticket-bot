from __future__ import annotations

from ..models import TaskConfig
from .base import BrowserDriver
from .mock_driver import MockHttpDriver
from .playwright_driver import PlaywrightDriver, is_playwright_installed


def create_driver(config: TaskConfig) -> BrowserDriver:
    if config.driver == "mock_http":
        return MockHttpDriver()
    if config.driver == "playwright":
        return PlaywrightDriver(config)

    # driver == "auto"
    if is_playwright_installed():
        return PlaywrightDriver(config)
    if config.adapter == "mock_site" or "127.0.0.1" in config.target_url or "localhost" in config.target_url:
        return MockHttpDriver()
    raise RuntimeError(
        "目標為外部網站，需要安裝 Playwright 才能開啟真實瀏覽器。\n"
        "請執行：pip install playwright && playwright install chromium"
    )


__all__ = ["BrowserDriver", "MockHttpDriver", "PlaywrightDriver", "create_driver", "is_playwright_installed"]
