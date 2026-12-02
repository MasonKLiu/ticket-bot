# Ticket Bot — 通用可擴充自動搶票輔助機器人

[![CI](https://github.com/MasonKLiu/ticket-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/MasonKLiu/ticket-bot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

一套採用 **Human-in-the-Loop（人工接手）** 設計的通用自動搶票輔助工具，內建：
- **開賣倒數與餘票監控引擎**（內建最低 500ms 輪詢間隔保護）
- **可擴充 Site Adapter 插件介面**（內建 `mock_site` 與 `generic_css`）
- **Playwright 真實瀏覽器驅動**（支援保留登入狀態的 `user_data_dir`）＋ **零依賴本機模擬驅動 (`mock_http`)**
- **本機 Web 控制面板**（即時狀態、參數調整、即時日誌、人工接手提示音效）
- **本機模擬售票測試站**（可隨時切換「倒數未開賣 / 開放購票 / 已售完」、測試庫存扣減與驗證碼暫停流程）

> **安全與合規原則**：本工具絕不實作任何驗證碼破解（CAPTCHA bypass）、反爬蟲規避或自動付款功能。當偵測到登入畫面、驗證碼或結帳付款頁時，會自動暫停並透過 Web 面板／終端機提醒由人工完成。

## 快速開始

### 1. 零依賴體驗（本機 Web 控制面板 + 模擬售票測試站）

不需額外安裝套件即可直接啟動並完整測試流程：

```powershell
cd g:\Mason\Tools\ticket-bot
python -m ticket_bot.cli web
```

啟動後開啟瀏覽器前往 `http://127.0.0.1:8080/`：
1. 點擊「本機模擬售票測試站」連結查看模擬頁面（`http://127.0.0.1:8765/`）。
2. 可先切換為「倒數未開賣」，按下「▶ 開始搶票輔助」，觀察機器人輪詢狀態。
3. 切換為「開放購票」，機器人會自動選區、填表，並在偵測到驗證碼時暫停並發出提示音。
4. 在模擬頁面查看 4 位數驗證碼並於控制面板輸入後點擊「我已完成人工操作，繼續」，即可完成訂票！

### 2. 安裝 Playwright 操作真實瀏覽器（選用）

若要對外部網站使用真實 Chromium 瀏覽器：

```powershell
pip install playwright
playwright install chromium
```

檢查環境狀態：

```powershell
python -m ticket_bot.cli doctor
```

## 常用 CLI 指令

```powershell
# 啟動本機 Web 控制面板（預設同時啟動模擬售票站）
python -m ticket_bot.cli web --port 8080 --mock-port 8765

# 單獨啟動本機模擬售票站
python -m ticket_bot.cli mock-server --port 8765 --mode countdown

# 直接以命令列執行任務
python -m ticket_bot.cli run --config config.example.json

# 驗證設定檔
python -m ticket_bot.cli validate config.example.json

# 列出可用 Adapters
python -m ticket_bot.cli list-adapters
```

## 撰寫自訂網站 Adapter

繼承 `ticket_bot.adapters.SiteAdapter` 並呼叫 `register_adapter()` 即可擴充新網站，或直接使用 `generic_css` Adapter 透過 `config.json` 的 `selectors` 欄位設定 CSS 選擇器。

## 執行測試

```powershell
cd g:\Mason\Tools\ticket-bot
python -m unittest discover -s tests -v
```

## 授權條款

本專案採用 [MIT License](LICENSE) 釋出。
