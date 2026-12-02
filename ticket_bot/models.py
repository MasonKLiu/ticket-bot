from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class BotState(str, Enum):
    IDLE = "idle"
    COUNTDOWN = "countdown"
    MONITORING = "monitoring"
    BOOKING = "booking"
    WAITING_FOR_HUMAN = "waiting_for_human"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


class CheckpointType(str, Enum):
    LOGIN = "login"
    CAPTCHA = "captcha"
    PAYMENT = "payment"
    MANUAL_CONFIRM = "manual_confirm"


@dataclass
class TicketPreferences:
    event_keyword: str = ""
    preferred_zones: list[str] = field(default_factory=list)
    quantity: int = 1
    buyer_name: str = ""
    buyer_email: str = ""
    buyer_phone: str = ""
    agree_terms: bool = True
    extra_fields: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "TicketPreferences":
        data = data or {}
        zones = data.get("preferred_zones", [])
        if isinstance(zones, str):
            zones = [z.strip() for z in zones.split(",") if z.strip()]
        return cls(
            event_keyword=str(data.get("event_keyword", "")),
            preferred_zones=[str(z) for z in zones],
            quantity=max(1, int(data.get("quantity", 1))),
            buyer_name=str(data.get("buyer_name", "")),
            buyer_email=str(data.get("buyer_email", "")),
            buyer_phone=str(data.get("buyer_phone", "")),
            agree_terms=bool(data.get("agree_terms", True)),
            extra_fields={str(k): str(v) for k, v in (data.get("extra_fields") or {}).items()},
        )


@dataclass
class TaskConfig:
    task_name: str = "Ticket Assistant Task"
    adapter: str = "mock_site"
    target_url: str = "http://127.0.0.1:8765/"
    driver: str = "auto"  # "auto", "playwright", "mock_http"
    headless: bool = False
    user_data_dir: str = ""
    sale_start_time: str = ""  # ISO-8601 string, e.g. "2026-12-02T16:00:00+08:00"
    poll_interval_ms: int = 1000
    max_wait_seconds: int = 300
    preferences: TicketPreferences = field(default_factory=TicketPreferences)
    selectors: dict[str, str] = field(default_factory=dict)

    MIN_POLL_INTERVAL_MS: int = 500

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.adapter.strip():
            errors.append("adapter 不能為空")
        if not self.target_url.strip().startswith(("http://", "https://")):
            errors.append("target_url 必須以 http:// 或 https:// 開頭")
        if self.driver not in ("auto", "playwright", "mock_http"):
            errors.append("driver 必須為 auto、playwright 或 mock_http")
        if self.poll_interval_ms < self.MIN_POLL_INTERVAL_MS:
            errors.append(f"poll_interval_ms 不可小於 {self.MIN_POLL_INTERVAL_MS}ms（避免過高頻率請求）")
        if self.max_wait_seconds < 5:
            errors.append("max_wait_seconds 不可小於 5 秒")
        if self.preferences.quantity < 1 or self.preferences.quantity > 10:
            errors.append("quantity 必須介於 1 到 10 之間")
        if self.sale_start_time:
            try:
                datetime.fromisoformat(self.sale_start_time)
            except ValueError:
                errors.append("sale_start_time 格式無效，請使用 ISO-8601（例如 2026-12-02T16:00:00+08:00）")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_name": self.task_name,
            "adapter": self.adapter,
            "target_url": self.target_url,
            "driver": self.driver,
            "headless": self.headless,
            "user_data_dir": self.user_data_dir,
            "sale_start_time": self.sale_start_time,
            "poll_interval_ms": self.poll_interval_ms,
            "max_wait_seconds": self.max_wait_seconds,
            "preferences": self.preferences.to_dict(),
            "selectors": dict(self.selectors),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskConfig":
        return cls(
            task_name=str(data.get("task_name", "Ticket Assistant Task")),
            adapter=str(data.get("adapter", "mock_site")),
            target_url=str(data.get("target_url", "http://127.0.0.1:8765/")),
            driver=str(data.get("driver", "auto")),
            headless=bool(data.get("headless", False)),
            user_data_dir=str(data.get("user_data_dir", "")),
            sale_start_time=str(data.get("sale_start_time", "")),
            poll_interval_ms=int(data.get("poll_interval_ms", 1000)),
            max_wait_seconds=int(data.get("max_wait_seconds", 300)),
            preferences=TicketPreferences.from_dict(data.get("preferences")),
            selectors={str(k): str(v) for k, v in (data.get("selectors") or {}).items()},
        )


@dataclass
class CheckpointInfo:
    checkpoint_type: CheckpointType
    message: str
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkpoint_type": self.checkpoint_type.value,
            "message": self.message,
            "url": self.url,
        }


@dataclass
class SaleStatus:
    is_available: bool
    reason: str = ""
    available_zones: list[str] = field(default_factory=list)


@dataclass
class BotEvent:
    timestamp: str
    level: str  # "info", "warn", "error", "action", "success"
    state: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        level: str,
        state: BotState,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> "BotEvent":
        return cls(
            timestamp=datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            level=level,
            state=state.value,
            message=message,
            details=details or {},
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RunResult:
    success: bool
    state: BotState
    message: str
    selected_zone: str = ""
    order_reference: str = ""
    attempts: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "state": self.state.value,
            "message": self.message,
            "selected_zone": self.selected_zone,
            "order_reference": self.order_reference,
            "attempts": self.attempts,
        }
