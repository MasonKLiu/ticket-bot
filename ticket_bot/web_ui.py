from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .adapters import list_adapters
from .config import default_config
from .drivers import is_playwright_installed
from .engine import TicketBotEngine
from .mock_server import MockTicketingServer
from .models import TaskConfig

_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Ticket Bot — 自動搶票輔助控制面板</title>
  <style>
    :root {
      --bg: #0b1120; --panel: #111827; --border: #1f2937;
      --text: #f3f4f6; --muted: #9ca3af; --accent: #3b82f6;
      --ok: #22c55e; --warn: #f59e0b; --err: #ef4444;
    }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: "Segoe UI", system-ui, sans-serif; background: var(--bg); color: var(--text); }
    header {
      display: flex; justify-content: space-between; align-items: center;
      padding: 16px 24px; border-bottom: 1px solid var(--border); background: #0f172a;
    }
    header h1 { margin: 0; font-size: 1.2rem; }
    .badges { display: flex; gap: 10px; align-items: center; font-size: 0.85rem; }
    .pill { padding: 4px 10px; border-radius: 999px; background: #1e293b; border: 1px solid #334155; }
    .pill.state-waiting_for_human { background: #451a03; border-color: var(--warn); color: #fde68a; font-weight: 700; }
    .pill.state-completed { background: #052e16; border-color: var(--ok); color: #bbf7d0; }
    .pill.state-failed { background: #450a0a; border-color: var(--err); color: #fecaca; }
    .pill.state-monitoring, .pill.state-booking { background: #172554; border-color: var(--accent); color: #bfdbfe; }
    main { max-width: 1200px; margin: 20px auto; padding: 0 20px; display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 18px; }
    @media (max-width: 900px) { main { grid-template-columns: 1fr; } }
    .card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px; }
    .card h2 { margin: 0 0 14px 0; font-size: 1rem; color: #e5e7eb; }
    .handoff {
      grid-column: 1 / -1; display: none; background: #451a03; border: 2px solid var(--warn);
      border-radius: 12px; padding: 16px 20px;
    }
    .handoff.active { display: block; }
    .handoff h3 { margin: 0 0 8px 0; color: #fde68a; }
    .handoff-row { display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    label { display: block; font-size: 0.82rem; color: var(--muted); margin-bottom: 4px; }
    input, select {
      width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid #374151;
      background: #0b1120; color: var(--text); font-size: 0.9rem; margin-bottom: 10px;
    }
    .btn-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
    button {
      padding: 9px 14px; border: none; border-radius: 8px; cursor: pointer;
      font-weight: 600; font-size: 0.9rem; color: white; background: var(--accent);
    }
    button:hover { filter: brightness(1.1); }
    button.secondary { background: #334155; }
    button.danger { background: #dc2626; }
    button.success { background: #16a34a; }
    button.warn { background: #d97706; }
    .log-box {
      background: #020617; border: 1px solid var(--border); border-radius: 8px;
      padding: 12px; height: 340px; overflow-y: auto; font-family: Consolas, monospace; font-size: 0.82rem;
    }
    .log-line { margin-bottom: 6px; line-height: 1.4; }
    .lvl-info { color: #93c5fd; }
    .lvl-success { color: #86efac; }
    .lvl-warn { color: #fcd34d; }
    .lvl-action { color: #fb923c; font-weight: 700; }
    .lvl-error { color: #fca5a5; }
    .zone-list { font-size: 0.88rem; margin: 10px 0; color: #cbd5e1; }
    a { color: #60a5fa; }
  </style>
</head>
<body>
  <header>
    <h1>🎫 Ticket Bot 控制面板</h1>
    <div class="badges">
      <span id="pw-badge" class="pill">Playwright: 檢查中...</span>
      <span id="state-badge" class="pill">狀態：idle</span>
    </div>
  </header>

  <main>
    <section id="handoff-banner" class="handoff">
      <h3>⚠️ 需要人工介入（合規保護：絕不繞過驗證碼或自動付款）</h3>
      <div id="handoff-msg"></div>
      <div class="handoff-row">
        <input id="human-captcha" type="text" placeholder="若為本機模擬驗證碼，可在此輸入 4 位數字（真實瀏覽器留空即可）" style="max-width: 380px; margin: 0;" />
        <button class="success" onclick="resumeHuman()">我已完成人工操作，繼續</button>
        <button class="danger" onclick="stopBot()">中止任務</button>
      </div>
    </section>

    <section class="card">
      <h2>任務設定</h2>
      <div class="grid-2">
        <div>
          <label>任務名稱</label>
          <input id="cfg-task-name" type="text" />
        </div>
        <div>
          <label>網站 Adapter</label>
          <select id="cfg-adapter"></select>
        </div>
      </div>
      <label>目標網址</label>
      <input id="cfg-url" type="text" />
      <div class="grid-2">
        <div>
          <label>瀏覽器驅動</label>
          <select id="cfg-driver">
            <option value="auto">auto（自動選擇）</option>
            <option value="playwright">playwright（真實瀏覽器）</option>
            <option value="mock_http">mock_http（本機模擬）</option>
          </select>
        </div>
        <div>
          <label>開賣時間（ISO-8601，留空立即開始）</label>
          <input id="cfg-sale-time" type="text" placeholder="2026-12-02T16:00:00+08:00" />
        </div>
      </div>
      <div class="grid-2">
        <div>
          <label>輪詢間隔（ms，最低 500）</label>
          <input id="cfg-poll-ms" type="number" min="500" step="100" />
        </div>
        <div>
          <label>購買張數（1–10）</label>
          <input id="cfg-qty" type="number" min="1" max="10" />
        </div>
      </div>
      <label>偏好票區順序（以逗號分隔）</label>
      <input id="cfg-zones" type="text" placeholder="VIP 特區, A 區搖滾站席, B 區看台" />
      <div class="grid-2">
        <div>
          <label>購票人姓名</label>
          <input id="cfg-name" type="text" />
        </div>
        <div>
          <label>聯絡電話</label>
          <input id="cfg-phone" type="text" />
        </div>
      </div>
      <label>Email</label>
      <input id="cfg-email" type="email" />
      <div class="btn-row">
        <button class="success" onclick="startBot()">▶ 開始搶票輔助</button>
        <button class="danger" onclick="stopBot()">■ 停止</button>
        <button class="secondary" onclick="saveConfig()">儲存設定</button>
      </div>
    </section>

    <div style="display: flex; flex-direction: column; gap: 18px;">
      <section id="mock-panel" class="card" style="display: none;">
        <h2>本機模擬售票測試站控制台</h2>
        <div style="font-size: 0.88rem; margin-bottom: 10px;">
          測試站網址：<a id="mock-url" href="#" target="_blank"></a>
        </div>
        <div class="btn-row">
          <button class="warn" onclick="setMockMode('countdown')">切換：倒數未開賣</button>
          <button class="success" onclick="setMockMode('open')">切換：開放購票</button>
          <button class="danger" onclick="setMockMode('sold_out')">切換：已售完</button>
          <button class="secondary" onclick="resetMock()">重設庫存</button>
        </div>
        <div id="mock-zones" class="zone-list"></div>
      </section>

      <section class="card">
        <h2>即時執行紀錄</h2>
        <div id="log-box" class="log-box"></div>
      </section>
    </div>
  </main>

  <script>
    let lastState = "";

    function playBeep() {
      try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = 880;
        gain.gain.value = 0.08;
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        setTimeout(() => { osc.stop(); ctx.close(); }, 220);
      } catch (_) {}
    }

    async function loadInit() {
      const res = await fetch("/api/config");
      const data = await res.json();
      const adapterSel = document.getElementById("cfg-adapter");
      adapterSel.innerHTML = data.adapters.map(a =>
        `<option value="${a.name}">${a.name} — ${a.description}</option>`
      ).join("");
      applyConfigToForm(data.config);

      const pwBadge = document.getElementById("pw-badge");
      pwBadge.textContent = data.playwright_installed ? "Playwright: 已安裝" : "Playwright: 未安裝（模擬模式）";

      if (data.mock_url) {
        document.getElementById("mock-panel").style.display = "block";
        const link = document.getElementById("mock-url");
        link.href = data.mock_url;
        link.textContent = data.mock_url;
      }
    }

    function applyConfigToForm(c) {
      document.getElementById("cfg-task-name").value = c.task_name || "";
      document.getElementById("cfg-adapter").value = c.adapter || "mock_site";
      document.getElementById("cfg-url").value = c.target_url || "";
      document.getElementById("cfg-driver").value = c.driver || "auto";
      document.getElementById("cfg-sale-time").value = c.sale_start_time || "";
      document.getElementById("cfg-poll-ms").value = c.poll_interval_ms || 1000;
      const p = c.preferences || {};
      document.getElementById("cfg-qty").value = p.quantity || 1;
      document.getElementById("cfg-zones").value = (p.preferred_zones || []).join(", ");
      document.getElementById("cfg-name").value = p.buyer_name || "";
      document.getElementById("cfg-phone").value = p.buyer_phone || "";
      document.getElementById("cfg-email").value = p.buyer_email || "";
    }

    function collectConfig() {
      return {
        task_name: document.getElementById("cfg-task-name").value.trim(),
        adapter: document.getElementById("cfg-adapter").value,
        target_url: document.getElementById("cfg-url").value.trim(),
        driver: document.getElementById("cfg-driver").value,
        sale_start_time: document.getElementById("cfg-sale-time").value.trim(),
        poll_interval_ms: parseInt(document.getElementById("cfg-poll-ms").value || "1000", 10),
        preferences: {
          preferred_zones: document.getElementById("cfg-zones").value.split(",").map(s => s.trim()).filter(Boolean),
          quantity: parseInt(document.getElementById("cfg-qty").value || "1", 10),
          buyer_name: document.getElementById("cfg-name").value.trim(),
          buyer_phone: document.getElementById("cfg-phone").value.trim(),
          buyer_email: document.getElementById("cfg-email").value.trim(),
          agree_terms: true
        }
      };
    }

    async function saveConfig() {
      const res = await fetch("/api/config", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(collectConfig())
      });
      const data = await res.json();
      if (!res.ok) alert("設定錯誤：" + (data.errors || [data.error]).join("\\n"));
    }

    async function startBot() {
      await saveConfig();
      const res = await fetch("/api/start", {method: "POST"});
      if (!res.ok) {
        const data = await res.json();
        alert(data.error || "無法啟動任務");
      }
      pollStatus();
    }

    async function stopBot() {
      await fetch("/api/stop", {method: "POST"});
      pollStatus();
    }

    async function resumeHuman() {
      const captcha = document.getElementById("human-captcha").value.trim();
      await fetch("/api/resume", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({captcha})
      });
      document.getElementById("human-captcha").value = "";
      pollStatus();
    }

    async function setMockMode(mode) {
      await fetch("/api/mock/mode", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mode})
      });
      pollStatus();
    }

    async function resetMock() {
      await fetch("/api/mock/reset", {method: "POST"});
      pollStatus();
    }

    async function pollStatus() {
      try {
        const res = await fetch("/api/status");
        const data = await res.json();
        const snap = data.status;
        const badge = document.getElementById("state-badge");
        badge.textContent = "狀態：" + snap.state;
        badge.className = "pill state-" + snap.state;

        const banner = document.getElementById("handoff-banner");
        if (snap.state === "waiting_for_human" && snap.checkpoint) {
          banner.classList.add("active");
          document.getElementById("handoff-msg").textContent = snap.checkpoint.message;
          if (lastState !== "waiting_for_human") playBeep();
        } else {
          banner.classList.remove("active");
        }
        lastState = snap.state;

        const logBox = document.getElementById("log-box");
        logBox.innerHTML = data.events.map(e =>
          `<div class="log-line lvl-${e.level}">[${e.timestamp}] [${e.level.toUpperCase()}] ${escapeHtml(e.message)}</div>`
        ).join("");
        logBox.scrollTop = logBox.scrollHeight;

        if (data.mock_state) {
          const zHtml = data.mock_state.zones.map(z =>
            `${escapeHtml(z.name)}: 剩餘 <strong>${z.remaining}</strong> 張 (NT$${z.price})`
          ).join(" ｜ ");
          document.getElementById("mock-zones").innerHTML =
            `模式：<strong>${data.mock_state.mode}</strong> ｜ 訂單數：${data.mock_state.orders_count}<br/>${zHtml}`;
        }
      } catch (_) {}
    }

    function escapeHtml(s) {
      return String(s).replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
    }

    loadInit().then(() => {
      pollStatus();
      setInterval(pollStatus, 700);
    });
  </script>
</body>
</html>"""


class WebControlPanel:
    """Local HTTP Web Control Panel for managing the TicketBotEngine."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        config: TaskConfig | None = None,
        start_mock_server: bool = True,
        mock_port: int = 8765,
    ) -> None:
        self.host = host
        self.port = port
        self.config = config or default_config()
        self.engine = TicketBotEngine(self.config)
        self.mock_server: MockTicketingServer | None = None
        self._start_mock_server = start_mock_server
        self._mock_port = mock_port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def start(self) -> None:
        if self._server is not None:
            return
        if self._start_mock_server:
            self.mock_server = MockTicketingServer(host=self.host, port=self._mock_port, mode="open")
            self.mock_server.start()
            if self.config.adapter == "mock_site" and "127.0.0.1" in self.config.target_url:
                self.config.target_url = self.mock_server.url

        panel = self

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

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
                return json.loads(raw or "{}")

            def do_GET(self) -> None:
                path = urllib.parse.urlparse(self.path).path
                if path == "/":
                    self._send_html(_DASHBOARD_HTML)
                    return
                if path == "/api/config":
                    with panel._lock:
                        self._send_json(
                            {
                                "config": panel.config.to_dict(),
                                "adapters": list_adapters(),
                                "playwright_installed": is_playwright_installed(),
                                "mock_url": panel.mock_server.url if panel.mock_server else None,
                            }
                        )
                    return
                if path == "/api/status":
                    with panel._lock:
                        self._send_json(
                            {
                                "status": panel.engine.snapshot(),
                                "events": panel.engine.get_events(limit=120),
                                "mock_state": panel.mock_server.state.to_dict() if panel.mock_server else None,
                            }
                        )
                    return
                self._send_json({"error": "Not found"}, status=404)

            def do_POST(self) -> None:
                path = urllib.parse.urlparse(self.path).path
                if path == "/api/config":
                    body = self._read_json()
                    with panel._lock:
                        merged = panel.config.to_dict()
                        merged.update({k: v for k, v in body.items() if k != "preferences"})
                        if "preferences" in body:
                            prefs = dict(merged.get("preferences", {}))
                            prefs.update(body["preferences"])
                            merged["preferences"] = prefs
                        new_cfg = TaskConfig.from_dict(merged)
                        errors = new_cfg.validate()
                        if errors:
                            self._send_json({"errors": errors}, status=400)
                            return
                        panel.config = new_cfg
                        panel.engine.config = new_cfg
                    self._send_json({"ok": True, "config": new_cfg.to_dict()})
                    return

                if path == "/api/start":
                    with panel._lock:
                        started = panel.engine.start_async()
                    if not started:
                        self._send_json({"error": "已有任務正在執行中"}, status=409)
                        return
                    self._send_json({"ok": True})
                    return

                if path == "/api/stop":
                    panel.engine.stop()
                    self._send_json({"ok": True})
                    return

                if path == "/api/resume":
                    body = self._read_json()
                    ok = panel.engine.resume_from_human({str(k): str(v) for k, v in body.items()})
                    self._send_json({"ok": ok}, status=200 if ok else 409)
                    return

                if path == "/api/mock/mode" and panel.mock_server:
                    body = self._read_json()
                    mode = str(body.get("mode", "open"))
                    if mode not in ("countdown", "open", "sold_out"):
                        self._send_json({"error": "invalid mode"}, status=400)
                        return
                    with panel.mock_server.state.lock:
                        panel.mock_server.state.mode = mode
                    self._send_json({"ok": True, "mock_state": panel.mock_server.state.to_dict()})
                    return

                if path == "/api/mock/reset" and panel.mock_server:
                    panel.mock_server.state.reset(mode="open", require_captcha=True)
                    self._send_json({"ok": True, "mock_state": panel.mock_server.state.to_dict()})
                    return

                self._send_json({"error": "Not found"}, status=404)

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="ticket-bot-web-ui",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self.engine.stop()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
            self._thread = None
        if self.mock_server is not None:
            self.mock_server.stop()
            self.mock_server = None
