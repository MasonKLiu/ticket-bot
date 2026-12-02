from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

from .adapters import list_adapters
from .config import default_config, load_config
from .drivers import is_playwright_installed
from .engine import TicketBotEngine
from .mock_server import MockTicketingServer
from .models import BotState
from .web_ui import WebControlPanel


def _cmd_doctor(_args: argparse.Namespace) -> int:
    pw_ok = is_playwright_installed()
    print("Ticket Bot 環境診斷")
    print(f"- Python 版本：{sys.version.split()[0]}")
    print(f"- Playwright：{'已安裝（可操作真實瀏覽器）' if pw_ok else '未安裝（僅能使用本機模擬模式；安裝指令：pip install playwright && playwright install chromium）'}")
    print("- 可用 Adapters：")
    for item in list_adapters():
        print(f"  * {item['name']}: {item['description']}")
    return 0


def _cmd_list_adapters(_args: argparse.Namespace) -> int:
    for item in list_adapters():
        print(f"{item['name']:<15} {item['description']}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    errors = cfg.validate()
    if errors:
        print("設定檔驗證失敗：", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print(f"設定檔驗證通過：{args.config}（adapter={cfg.adapter}, target={cfg.target_url}）")
    return 0


def _cmd_mock_server(args: argparse.Namespace) -> int:
    server = MockTicketingServer(host=args.host, port=args.port, mode=args.mode)
    server.start()
    print(f"本機模擬售票網站已啟動：{server.url}（模式：{args.mode}）")
    print("按 Ctrl+C 停止伺服器。")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.stop()
        print("\n已停止本機模擬售票網站。")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config) if args.config else default_config()
    if args.driver:
        cfg.driver = args.driver
    if args.headless:
        cfg.headless = True

    engine = TicketBotEngine(cfg)

    def _on_event(evt) -> None:
        print(f"[{evt.timestamp}] [{evt.level.upper()}] ({evt.state}) {evt.message}", flush=True)

    engine.add_listener(_on_event)

    def _input_watcher() -> None:
        while engine.state not in (BotState.COMPLETED, BotState.FAILED, BotState.STOPPED):
            if engine.state == BotState.WAITING_FOR_HUMAN:
                cp = engine.checkpoint
                prompt = (
                    "\n>>> 請先完成人工操作（若為模擬驗證碼可直接輸入 4 位數字，否則直接按 Enter 繼續）："
                    if cp
                    else "\n>>> 按 Enter 繼續："
                )
                try:
                    user_val = input(prompt).strip()
                except EOFError:
                    engine.stop()
                    return
                payload = {"captcha": user_val} if user_val else {}
                engine.resume_from_human(payload)
            time.sleep(0.2)

    watcher = threading.Thread(target=_input_watcher, daemon=True)
    watcher.start()

    try:
        result = engine.run()
    except KeyboardInterrupt:
        engine.stop()
        return 130

    return 0 if result.success else 1


def _cmd_web(args: argparse.Namespace) -> int:
    cfg = load_config(args.config) if args.config else default_config()
    panel = WebControlPanel(
        host=args.host,
        port=args.port,
        config=cfg,
        start_mock_server=not args.no_mock_server,
        mock_port=args.mock_port,
    )
    panel.start()
    print(f"Web 控制面板已啟動：{panel.url}")
    if panel.mock_server:
        print(f"內建模擬售票站已啟動：{panel.mock_server.url}")
    print("按 Ctrl+C 停止服務。")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        panel.stop()
        print("\n已停止 Web 控制面板。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ticket-bot",
        description="通用可擴充自動搶票輔助機器人（支援人工驗證碼/付款接手與本機 Web 控制面板）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_web = sub.add_parser("web", help="啟動本機 Web 控制面板（預設同時啟動模擬售票測試站）")
    p_web.add_argument("--host", default="127.0.0.1")
    p_web.add_argument("--port", type=int, default=8080)
    p_web.add_argument("--mock-port", type=int, default=8765)
    p_web.add_argument("--no-mock-server", action="store_true", help="不自動啟動本機模擬售票站")
    p_web.add_argument("--config", type=Path, help="載入指定 JSON 設定檔")
    p_web.set_defaults(func=_cmd_web)

    p_run = sub.add_parser("run", help="以命令列直接執行單次購票任務")
    p_run.add_argument("--config", type=Path, help="JSON 設定檔路徑（預設讀取 config.example.json）")
    p_run.add_argument("--driver", choices=["auto", "playwright", "mock_http"], help="覆寫驅動程式類型")
    p_run.add_argument("--headless", action="store_true", help="無頭模式執行 Playwright")
    p_run.set_defaults(func=_cmd_run)

    p_mock = sub.add_parser("mock-server", help="單獨啟動本機模擬售票測試站")
    p_mock.add_argument("--host", default="127.0.0.1")
    p_mock.add_argument("--port", type=int, default=8765)
    p_mock.add_argument("--mode", choices=["countdown", "open", "sold_out"], default="open")
    p_mock.set_defaults(func=_cmd_mock_server)

    p_val = sub.add_parser("validate", help="驗證設定檔格式與安全限制")
    p_val.add_argument("config", type=Path, help="JSON 設定檔路徑")
    p_val.set_defaults(func=_cmd_validate)

    p_list = sub.add_parser("list-adapters", help="列出所有已註冊的網站 Adapter")
    p_list.set_defaults(func=_cmd_list_adapters)

    p_doc = sub.add_parser("doctor", help="檢查 Python 與 Playwright 環境狀態")
    p_doc.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
