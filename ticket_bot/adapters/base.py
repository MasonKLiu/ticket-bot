from __future__ import annotations

from abc import ABC, abstractmethod

from ..drivers.base import BrowserDriver
from ..models import CheckpointInfo, SaleStatus, TaskConfig, TicketPreferences


class SiteAdapter(ABC):
    """Plugin interface for supporting different ticketing websites."""

    name: str = "base"
    description: str = ""

    def __init__(self, config: TaskConfig) -> None:
        self.config = config

    @abstractmethod
    def check_sale_status(self, driver: BrowserDriver) -> SaleStatus:
        """Inspect current page and return whether tickets can be purchased now."""

    @abstractmethod
    def select_tickets(self, driver: BrowserDriver, prefs: TicketPreferences) -> str:
        """Choose preferred ticket zone and quantity. Return the chosen zone name."""

    @abstractmethod
    def fill_buyer_form(self, driver: BrowserDriver, prefs: TicketPreferences) -> None:
        """Fill buyer contact fields and accept terms."""

    @abstractmethod
    def detect_human_checkpoint(self, driver: BrowserDriver) -> CheckpointInfo | None:
        """Detect login walls, CAPTCHAs, or payment screens that require human action."""

    def apply_human_input(
        self,
        driver: BrowserDriver,
        checkpoint: CheckpointInfo,
        payload: dict[str, str],
    ) -> None:
        """Apply optional user-provided input (e.g., manual CAPTCHA text in mock mode)."""

    @abstractmethod
    def submit_order(self, driver: BrowserDriver) -> str:
        """Submit the order form and return an order reference if completed."""
