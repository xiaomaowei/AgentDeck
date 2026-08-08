# AgentDeck ESP32

[English](README.md)

> **維護分支：** 此為 `codex/esp32` 維護的 ESP32 版本。Android 是 `main`
> 分支目前主要維護的版本；此分支保留 LILYGO T-Display-S3 儀表板與桌面 Bridge。

AgentDeck 將 [LILYGO T-Display-S3](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/)
變成 AI 程式設計代理的常駐狀態儀表板。本機 Python Bridge 接收生命週期 Hooks，
再透過 USB CDC Serial 將供應商中立的 JSON 協定傳送到 ESP32。現行實作支援 Codex
Hooks，且裝置協定不綁定單一供應商。

## 包含內容

- T-Display-S3 170x320 顯示器的 ESP32-S3 韌體
- Python 3.13 桌面 Bridge、本機 HTTP 端點、USB 自動偵測與重連
- Codex 生命週期 Hook 範例與全域 Hook 安裝程式
- 版本化的 AgentDeck Protocol v1 Schema 與範例

T-Display-S3 使用 8-bit I8080 匯流排上的 ST7789V 面板。韌體腳位依循 LILYGO
官方板子設定，請勿套用其他顯示器板子的腳位。請參考 [LILYGO Wiki](https://wiki.lilygo.cc/zh/products/t-display-series/t-display-s3/)
與[官方範例](https://github.com/Xinyuan-LilyGO/T-Display-S3)。

## 前置需求

- Windows 10/11、Git 與 Python 3.13 以上
- PlatformIO Core 或 VS Code 的 PlatformIO 擴充功能
- LILYGO T-Display-S3 與可傳輸資料的 USB-C 線
- 已在此電腦個別登入的 Codex Desktop 或 Codex CLI

不得提交或複製 `.env`、`.venv`、`.pio`、`.codex/hooks.json`、Codex Token、
Wi-Fi 憑證或其他本機機密資料。

## 複製與初次設定

```powershell
git clone --branch codex/esp32 <repository-url>
cd AgentDesk

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
```

啟動並確認本機 Bridge：

```powershell
agentdeck-bridge
Invoke-RestMethod http://127.0.0.1:8765/health
```

Bridge 預設綁定 `127.0.0.1:8765`。請維持此本機回送設定；若要公開到 LAN，必須先
加入驗證與傳輸安全機制。

## 設定 Codex Hooks

AgentDeck 使用官方 Codex 生命週期 Hooks，不使用終端機內容解析或輪詢。先複製
專案範例，再在 Codex CLI 檢閱並信任：

```powershell
Copy-Item .\.codex\hooks.example.json .\.codex\hooks.json
codex
# 輸入：/hooks
```

若要監控所有專案，請在此儲存庫執行一次安裝程式：

```powershell
.\.codex\install-global-hooks.ps1
```

以 `/hooks` 信任產生的使用者層級 Hook，開啟新的 Codex 對話，並持續執行
`agentdeck-bridge`。請勿同時啟用全域及專案本機 Hooks，因為相符 Hooks 會同時執行。
事件與核准行為請見 [docs/hooks.md](docs/hooks.md)。

## 建置、燒錄與執行 ESP32

> **風險：燒錄會覆寫連接開發板上的程式。** 上傳前請確認 USB 裝置，並關閉任何
> Serial Monitor。

```powershell
.\.venv\Scripts\pio.exe run -d firmware
.\.venv\Scripts\pio.exe run -d firmware --target upload --upload-port COM3
```

請使用 Windows 顯示的實際連接埠；`COM3` 僅為範例。若無法連線燒錄，請按住 **BOOT**、
按下再放開 **RESET**、放開 **BOOT**、執行上傳命令，最後按一次 **RESET**。燒錄後請
保持資料線連接、啟動 Bridge，並確認 `/health` 回應。Bridge 會自動選取 Espressif
USB CDC 裝置，也可指定連接埠：

```powershell
$env:AGENTDECK_SERIAL_PORT = "COM3"
agentdeck-bridge
```

同一時間只有一個程序能開啟 COM 埠；啟動 Bridge 前請停止 `pio device monitor`。詳見
[docs/flashing.md](docs/flashing.md) 與 [docs/configuration.md](docs/configuration.md)。

## Bridge 設定

| 變數 | 預設值 | 用途 |
| --- | --- | --- |
| `AGENTDECK_HOST` | `127.0.0.1` | 本機 Hook HTTP 監聽位址 |
| `AGENTDECK_PORT` | `8765` | 本機 Hook HTTP 連接埠 |
| `AGENTDECK_BRIDGE_URL` | `http://127.0.0.1:8765` | Hook 用戶端目的位址 |
| `AGENTDECK_APPROVAL_TIMEOUT` | `300` | 裝置核准等待秒數 |
| `AGENTDECK_HOOK_TIMEOUT` | `310` | Hook HTTP 用戶端逾時秒數 |
| `AGENTDECK_SERIAL_PORT` | auto | 可選的序列埠，例如 `COM3` |
| `AGENTDECK_SERIAL_BAUD` | `115200` | USB CDC 序列埠鮑率 |
| `AGENTDECK_USB_ENABLED` | `1` | 啟用 ESP32 USB Serial 傳輸 |

裝置按鈕可切換專案／對話、檢視用量，並對支援的 Codex `PermissionRequest` 執行
核准或拒絕。若 Bridge 無法使用或核准逾時，Hooks 會 fail-open，Codex 仍會顯示原有的
核准 UI。

## 開發與驗證

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\.venv\Scripts\pio.exe run -d firmware -s
git diff --check
```

協定細節請見 [docs/protocol.md](docs/protocol.md)；
[protocol/agentdeck-v1.schema.json](protocol/agentdeck-v1.schema.json) 是權威 Schema。
貢獻規範請見 [CONTRIBUTING.md](CONTRIBUTING.md) 與 [docs/development.md](docs/development.md)。

## 授權

AgentDeck 採用 [GNU GPL v3](LICENSE) 授權。

