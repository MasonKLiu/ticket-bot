from __future__ import annotations

import html
import json
import secrets
import threading
import urllib.parse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class MockZone:
    name: str
    price: int
    remaining: int


@dataclass
class MockSiteState:
    event_title: str = "2026 台北小巨蛋巡迴演唱會（模擬測試場）"
    mode: str = "open"  # "countdown", "open", "sold_out"
    require_captcha: bool = True
    captcha_code: str = field(default_factory=lambda: f"{secrets.randbelow(9000) + 1000}")
    zones: list[MockZone] = field(
        default_factory=lambda: [
            MockZone("VIP 特區", 5800, 4),
            MockZone("A 區搖滾站席", 3800, 12),
            MockZone("B 區看台", 2400, 25),
        ]
    )
    orders: list[dict[str, Any]] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)

    def reset(self, mode: str = "open", require_captcha: bool = True) -> None:
        with self.lock:
            self.mode = mode
            self.require_captcha = require_captcha
            self.captcha_code = f"{secrets.randbelow(9000) + 1000}"
            self.zones = [
                MockZone("VIP 特區", 5800, 4),
                MockZone("A 區搖滾站席", 3800, 12),
                MockZone("B 區看台", 2400, 25),
            ]
            self.orders.clear()

    def to_dict(self) -> dict[str, Any]:
        with self.lock:
            return {
                "event_title": self.event_title,
                "mode": self.mode,
                "require_captcha": self.require_captcha,
                "zones": [
                    {"name": z.name, "price": z.price, "remaining": z.remaining}
                    for z in self.zones
                ],
                "orders_count": len(self.orders),
                "recent_orders": self.orders[-10:],
            }


def _render_home_html(state: MockSiteState, error_msg: str = "") -> str:
    with state.lock:
        title = html.escape(state.event_title)
        mode = state.mode
        require_captcha = state.require_captcha
        captcha_code = state.captcha_code
        zones = list(state.zones)

    error_html = (
        f'<div id="error-banner" class="banner error">{html.escape(error_msg)}</div>'
        if error_msg
        else ""
    )

    if mode == "countdown":
        body_section = """
        <div id="countdown-banner" class="banner warn">
          <h2>尚未開賣（模擬倒數中）</h2>
          <p>請在控制面板切換為「開放購票 (open)」以模擬開賣瞬間。</p>
        </div>
        """
    elif mode == "sold_out":
        body_section = """
        <div id="sold-out-banner" class="banner error">
          <h2>目前所有票區已售完</h2>
          <p>請在控制面板切換為「開放購票 (open)」以模擬釋票。</p>
        </div>
        """
    else:
        options_html = []
        for z in zones:
            avail = "true" if z.remaining > 0 else "false"
            disabled = "" if z.remaining > 0 else " disabled"
            label = f"{z.name} — NT${z.price:,}（剩餘 {z.remaining} 張）"
            options_html.append(
                f'<option value="{html.escape(z.name)}" data-available="{avail}"{disabled}>'
                f"{html.escape(label)}</option>"
            )

        captcha_html = ""
        if require_captcha:
            captcha_html = f"""
            <div id="captcha-box" class="captcha-box">
              <div id="captcha-hint">請輸入下方 4 位數模擬人工驗證碼：<strong>{html.escape(captcha_code)}</strong></div>
              <label for="captcha-input">驗證碼（僅供人工輸入）</label>
              <input id="captcha-input" name="captcha" type="text" placeholder="請輸入 4 位數字" autocomplete="off" />
            </div>
            """

        body_section = f"""
        <form id="booking-form" method="POST" action="/order">
          <div class="field">
            <label for="zone-select">選擇票區</label>
            <select id="zone-select" name="zone">
              {''.join(options_html)}
            </select>
          </div>
          <div class="field">
            <label for="qty-select">購買張數</label>
            <select id="qty-select" name="quantity">
              <option value="1">1 張</option>
              <option value="2">2 張</option>
              <option value="3">3 張</option>
              <option value="4">4 張</option>
            </select>
          </div>
          <div class="field">
            <label for="buyer-name">購票人姓名</label>
            <input id="buyer-name" name="buyer_name" type="text" required />
          </div>
          <div class="field">
            <label for="buyer-email">Email</label>
            <input id="buyer-email" name="buyer_email" type="email" required />
          </div>
          <div class="field">
            <label for="buyer-phone">聯絡電話</label>
            <input id="buyer-phone" name="buyer_phone" type="text" required />
          </div>
          <div class="field checkbox">
            <label><input id="agree-terms" name="agree_terms" type="checkbox" /> 我已閱讀並同意購票條款</label>
          </div>
          {captcha_html}
          <button id="submit-order" type="submit">送出訂票</button>
        </form>
        """

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <title>{title}</title>
  <style>
    body {{ font-family: "Segoe UI", system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px; }}
    .card {{ max-width: 640px; margin: 0 auto; background: #1e293b; border-radius: 14px; padding: 28px; box-shadow: 0 12px 32px rgba(0,0,0,0.35); }}
    h1 {{ margin-top: 0; font-size: 1.5rem; color: #f8fafc; }}
    .meta {{ color: #94a3b8; font-size: 0.9rem; margin-bottom: 20px; }}
    .banner {{ padding: 14px 16px; border-radius: 10px; margin-bottom: 18px; }}
    .banner.warn {{ background: #451a03; border: 1px solid #f59e0b; color: #fde68a; }}
    .banner.error {{ background: #450a0a; border: 1px solid #ef4444; color: #fecaca; }}
    .banner.ok {{ background: #052e16; border: 1px solid #22c55e; color: #bbf7d0; }}
    .field {{ margin-bottom: 14px; }}
    .field label {{ display: block; margin-bottom: 6px; font-size: 0.9rem; color: #cbd5e1; }}
    .field input[type="text"], .field input[type="email"], .field select {{
      width: 100%; box-sizing: border-box; padding: 10px 12px; border-radius: 8px;
      border: 1px solid #334155; background: #0f172a; color: #f8fafc; font-size: 0.95rem;
    }}
    .captcha-box {{ background: #172554; border: 1px solid #3b82f6; padding: 14px; border-radius: 10px; margin: 16px 0; }}
    button {{ width: 100%; padding: 12px; border: none; border-radius: 10px; background: #3b82f6; color: white; font-size: 1rem; font-weight: 600; cursor: pointer; }}
    button:hover {{ background: #2563eb; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{title}</h1>
    <div class="meta">本機模擬售票測試站（模式：<strong>{html.escape(mode)}</strong>）</div>
    {error_html}
    {body_section}
  </div>
</body>
</html>"""


def _render_confirmation_html(order: dict[str, Any]) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <title>訂票成功</title>
  <style>
    body {{ font-family: "Segoe UI", system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px; }}
    .card {{ max-width: 640px; margin: 0 auto; background: #1e293b; border-radius: 14px; padding: 28px; }}
    .ok {{ background: #052e16; border: 1px solid #22c55e; color: #bbf7d0; padding: 16px; border-radius: 10px; }}
    a {{ color: #60a5fa; }}
  </style>
</head>
<body>
  <div class="card" id="order-confirmation">
    <div class="ok">
      <h2>訂票成功！</h2>
      <p>訂單編號：<strong id="order-ref">{html.escape(order['order_ref'])}</strong></p>
      <p>票區：{html.escape(order['zone'])} × {order['quantity']} 張（總計 NT${order['total_price']:,}）</p>
      <p>購票人：{html.escape(order['buyer_name'])}（{html.escape(order['buyer_email'])}）</p>
    </div>
    <p><a href="/">返回模擬售票頁</a></p>
  </div>
</body>
</html>"""


class MockTicketingServer:
    """Embeddable local HTTP server simulating a ticketing website."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8765, mode: str = "open") -> None:
        self.host = host
        self.port = port
        self.state = MockSiteState(mode=mode)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def start(self) -> None:
        if self._server is not None:
            return
        state = self.state

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                pass

            def _send_html(self, body: str, status: int = 200) -> None:
                data = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                path = urllib.parse.urlparse(self.path).path
                if path == "/":
                    self._send_html(_render_home_html(state))
                elif path == "/api/state":
                    self._send_json(state.to_dict())
                else:
                    self._send_json({"error": "Not found"}, status=404)

            def do_POST(self) -> None:
                path = urllib.parse.urlparse(self.path).path
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", errors="replace")

                if path == "/api/mode":
                    payload = json.loads(raw or "{}")
                    mode = str(payload.get("mode", "open"))
                    if mode not in ("countdown", "open", "sold_out"):
                        self._send_json({"error": "invalid mode"}, status=400)
                        return
                    with state.lock:
                        state.mode = mode
                        if "require_captcha" in payload:
                            state.require_captcha = bool(payload["require_captcha"])
                    self._send_json(state.to_dict())
                    return

                if path == "/api/reset":
                    payload = json.loads(raw or "{}")
                    state.reset(
                        mode=str(payload.get("mode", "open")),
                        require_captcha=bool(payload.get("require_captcha", True)),
                    )
                    self._send_json(state.to_dict())
                    return

                if path == "/order":
                    form = {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
                    with state.lock:
                        if state.mode != "open":
                            self._send_html(_render_home_html(state, "目前尚未開放購票。"), status=400)
                            return
                        if state.require_captcha and form.get("captcha", "").strip() != state.captcha_code:
                            self._send_html(_render_home_html(state, "驗證碼錯誤，請重新確認頁面上的驗證碼。"))
                            return
                        zone_name = form.get("zone", "")
                        qty = max(1, int(form.get("quantity", "1") or "1"))
                        zone_obj = next((z for z in state.zones if z.name == zone_name), None)
                        if not zone_obj or zone_obj.remaining < qty:
                            self._send_html(_render_home_html(state, "所選票區庫存不足，請改選其他票區。"))
                            return
                        zone_obj.remaining -= qty
                        order = {
                            "order_ref": f"ORD-{secrets.token_hex(3).upper()}",
                            "zone": zone_obj.name,
                            "quantity": qty,
                            "total_price": zone_obj.price * qty,
                            "buyer_name": form.get("buyer_name", ""),
                            "buyer_email": form.get("buyer_email", ""),
                            "buyer_phone": form.get("buyer_phone", ""),
                        }
                        state.orders.append(order)
                        state.captcha_code = f"{secrets.randbelow(9000) + 1000}"
                    self._send_html(_render_confirmation_html(order))
                    return

                self._send_json({"error": "Not found"}, status=404)

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="mock-ticketing-server",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
            self._thread = None
