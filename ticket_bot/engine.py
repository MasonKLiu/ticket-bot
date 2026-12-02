from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Callable

from .adapters import get_adapter
from .adapters.base import SiteAdapter
from .drivers import create_driver
from .drivers.base import BrowserDriver
from .models import BotEvent, BotState, CheckpointInfo, RunResult, TaskConfig

EventListener = Callable[[BotEvent], None]


class TicketBotEngine:
    """Human-in-the-loop ticket booking state machine."""

    def __init__(
        self,
        config: TaskConfig,
        driver_factory: Callable[[TaskConfig], BrowserDriver] | None = None,
        adapter_factory: Callable[[TaskConfig], SiteAdapter] | None = None,
    ) -> None:
        self.config = config
        self._driver_factory = driver_factory or create_driver
        self._adapter_factory = adapter_factory or (lambda cfg: get_adapter(cfg.adapter, cfg))

        self._state = BotState.IDLE
        self._checkpoint: CheckpointInfo | None = None
        self._last_result: RunResult | None = None
        self._events: list[BotEvent] = []
        self._listeners: list[EventListener] = []
        self._lock = threading.RLock()

        self._stop_event = threading.Event()
        self._human_resume_event = threading.Event()
        self._human_payload: dict[str, str] = {}
        self._worker: threading.Thread | None = None
        self._attempts = 0
        self._selected_zone = ""

    @property
    def state(self) -> BotState:
        with self._lock:
            return self._state

    @property
    def checkpoint(self) -> CheckpointInfo | None:
        with self._lock:
            return self._checkpoint

    @property
    def last_result(self) -> RunResult | None:
        with self._lock:
            return self._last_result

    def add_listener(self, listener: EventListener) -> None:
        with self._lock:
            self._listeners.append(listener)

    def remove_listener(self, listener: EventListener) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def get_events(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [e.to_dict() for e in self._events[-limit:]]

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "state": self._state.value,
                "task_name": self.config.task_name,
                "adapter": self.config.adapter,
                "target_url": self.config.target_url,
                "driver": self.config.driver,
                "attempts": self._attempts,
                "selected_zone": self._selected_zone,
                "checkpoint": self._checkpoint.to_dict() if self._checkpoint else None,
                "last_result": self._last_result.to_dict() if self._last_result else None,
            }

    def _set_state(self, new_state: BotState) -> None:
        with self._lock:
            self._state = new_state

    def _emit(self, level: str, message: str, details: dict | None = None) -> BotEvent:
        with self._lock:
            event = BotEvent.create(level=level, state=self._state, message=message, details=details)
            self._events.append(event)
            if len(self._events) > 500:
                self._events = self._events[-500:]
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(event)
            except Exception:
                pass
        return event

    def start_async(self) -> bool:
        with self._lock:
            if self._worker and self._worker.is_alive():
                return False
            self._stop_event.clear()
            self._human_resume_event.clear()
            self._human_payload.clear()
            self._checkpoint = None
            self._last_result = None
            self._attempts = 0
            self._selected_zone = ""
            self._worker = threading.Thread(target=self.run, name="ticket-bot-worker", daemon=True)
            self._worker.start()
            return True

    def stop(self) -> None:
        self._stop_event.set()
        self._human_resume_event.set()
        self._emit("warn", "已收到停止指令，正在中止任務...")

    def resume_from_human(self, payload: dict[str, str] | None = None) -> bool:
        with self._lock:
            if self._state != BotState.WAITING_FOR_HUMAN:
                return False
            self._human_payload = dict(payload or {})
            self._checkpoint = None
            self._human_resume_event.set()
        self._emit("info", "人工步驟已完成，機器人繼續執行。")
        return True

    def _wait_for_human(self, checkpoint: CheckpointInfo) -> bool:
        with self._lock:
            self._state = BotState.WAITING_FOR_HUMAN
            self._checkpoint = checkpoint
            self._human_resume_event.clear()
            self._human_payload.clear()

        self._emit(
            "action",
            f"需要人工介入（{checkpoint.checkpoint_type.value}）：{checkpoint.message}",
            details=checkpoint.to_dict(),
        )
        while not self._human_resume_event.is_set():
            if self._stop_event.is_set():
                return False
            self._human_resume_event.wait(timeout=0.2)
        return not self._stop_event.is_set()

    def _wait_for_sale_start(self) -> bool:
        if not self.config.sale_start_time:
            return True
        target_dt = datetime.fromisoformat(self.config.sale_start_time)
        if target_dt.tzinfo is None:
            target_dt = target_dt.replace(tzinfo=datetime.now().astimezone().tzinfo)

        now = datetime.now(timezone.utc).astimezone()
        remaining = (target_dt - now).total_seconds()
        if remaining <= 0:
            return True

        self._set_state(BotState.COUNTDOWN)
        self._emit(
            "info",
            f"進入開賣倒數模式，目標時間：{target_dt.isoformat(timespec='seconds')}（剩餘 {remaining:.1f} 秒）",
        )
        last_log = 0.0
        while not self._stop_event.is_set():
            now = datetime.now(timezone.utc).astimezone()
            remaining = (target_dt - now).total_seconds()
            if remaining <= 0:
                self._emit("info", "開賣時間到！立即開始偵測與購票流程。")
                return True
            if time.monotonic() - last_log >= 5.0 or remaining <= 3.0:
                self._emit("info", f"距離開賣還有 {remaining:.1f} 秒...")
                last_log = time.monotonic()
            sleep_sec = min(0.5, max(0.05, remaining / 2))
            self._stop_event.wait(timeout=sleep_sec)
        return False

    def run(self) -> RunResult:
        errors = self.config.validate()
        if errors:
            self._set_state(BotState.FAILED)
            msg = "設定驗證失敗：" + "；".join(errors)
            self._emit("error", msg)
            result = RunResult(success=False, state=BotState.FAILED, message=msg)
            self._last_result = result
            return result

        driver: BrowserDriver | None = None
        try:
            adapter = self._adapter_factory(self.config)
            driver = self._driver_factory(self.config)
            self._emit(
                "info",
                f"啟動任務「{self.config.task_name}」（Adapter: {adapter.name}, Driver: {driver.name}）",
            )

            if not self._wait_for_sale_start():
                return self._finish(BotState.STOPPED, False, "任務在倒數階段被使用者中止。")

            self._set_state(BotState.MONITORING)
            self._emit("info", f"前往目標頁面：{self.config.target_url}")
            driver.goto(self.config.target_url)

            # Check initial login wall before polling
            initial_cp = adapter.detect_human_checkpoint(driver)
            if initial_cp and initial_cp.checkpoint_type.value == "login":
                if not self._wait_for_human(initial_cp):
                    return self._finish(BotState.STOPPED, False, "使用者在登入階段中止任務。")
                self._set_state(BotState.MONITORING)

            deadline = time.monotonic() + self.config.max_wait_seconds
            poll_sec = max(self.config.MIN_POLL_INTERVAL_MS, self.config.poll_interval_ms) / 1000.0

            while not self._stop_event.is_set():
                self._attempts += 1
                status = adapter.check_sale_status(driver)
                if status.is_available:
                    self._emit(
                        "success",
                        f"第 {self._attempts} 次偵測：發現可購票券！{status.reason}",
                        details={"available_zones": status.available_zones},
                    )
                    break

                if time.monotonic() >= deadline:
                    return self._finish(
                        BotState.FAILED,
                        False,
                        f"超過最大等待時間（{self.config.max_wait_seconds} 秒），仍未偵測到可購票券。",
                    )

                self._emit("info", f"第 {self._attempts} 次偵測：{status.reason or '尚未開放或已售完'}，等待重新整理...")
                if self._stop_event.wait(timeout=poll_sec):
                    return self._finish(BotState.STOPPED, False, "任務在監控階段被使用者中止。")
                driver.reload()

            if self._stop_event.is_set():
                return self._finish(BotState.STOPPED, False, "任務已被使用者中止。")

            self._set_state(BotState.BOOKING)
            self._emit("info", "開始執行自動選票與表單填寫...")

            selected_zone = adapter.select_tickets(driver, self.config.preferences)
            self._selected_zone = selected_zone
            self._emit(
                "info",
                f"已選擇票區「{selected_zone}」，張數：{self.config.preferences.quantity}",
            )

            adapter.fill_buyer_form(driver, self.config.preferences)
            self._emit("info", "已完成購票人基本資料與條款勾選。")

            # Human-in-the-loop checkpoints: never bypass CAPTCHA or auto-pay
            checkpoint = adapter.detect_human_checkpoint(driver)
            while checkpoint is not None:
                if not self._wait_for_human(checkpoint):
                    return self._finish(BotState.STOPPED, False, "使用者在人工驗證/確認階段中止任務。")
                self._set_state(BotState.BOOKING)
                adapter.apply_human_input(driver, checkpoint, self._human_payload)
                order_ref = adapter.submit_order(driver)
                if order_ref:
                    return self._finish(
                        BotState.COMPLETED,
                        True,
                        f"訂單已送出！訂單編號：{order_ref}",
                        order_reference=order_ref,
                    )
                next_cp = adapter.detect_human_checkpoint(driver)
                if next_cp and next_cp.checkpoint_type == checkpoint.checkpoint_type:
                    # Still on the same checkpoint (e.g. wrong captcha or payment confirmation)
                    checkpoint = next_cp
                    continue
                checkpoint = next_cp

            order_ref = adapter.submit_order(driver)
            if order_ref:
                return self._finish(
                    BotState.COMPLETED,
                    True,
                    f"訂單已送出！訂單編號：{order_ref}",
                    order_reference=order_ref,
                )

            return self._finish(
                BotState.COMPLETED,
                True,
                "已完成自動填表並送出，請在瀏覽器確認最終付款畫面。",
            )
        except Exception as exc:
            self._set_state(BotState.FAILED)
            msg = f"執行過程發生錯誤：{exc}"
            self._emit("error", msg)
            result = RunResult(
                success=False,
                state=BotState.FAILED,
                message=msg,
                selected_zone=self._selected_zone,
                attempts=self._attempts,
            )
            self._last_result = result
            return result
        finally:
            if driver is not None:
                try:
                    driver.close()
                except Exception:
                    pass

    def _finish(
        self,
        state: BotState,
        success: bool,
        message: str,
        order_reference: str = "",
    ) -> RunResult:
        self._set_state(state)
        level = "success" if success else ("warn" if state == BotState.STOPPED else "error")
        self._emit(level, message, details={"order_reference": order_reference} if order_reference else None)
        result = RunResult(
            success=success,
            state=state,
            message=message,
            selected_zone=self._selected_zone,
            order_reference=order_reference,
            attempts=self._attempts,
        )
        self._last_result = result
        return result
