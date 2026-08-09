# AgentDeck Android

[English](README.md)

> **ESP32 版本目前暫停開發。** `main` 分支以 Android 版本為主；ESP32 原始碼保留並維護於本機 `codex/esp32` 分支。此說明不代表該分支已存在於遠端。

AgentDeck 將以 USB 連接的 Android 手機變成 AI 程式設計代理的常駐儀表板。本機 Python Bridge 接收 Codex 生命週期 Hooks，並透過 `adb reverse` 將供應商中立的儀表板 API 串流到原生 Android App。

## 包含內容

- 支援直式／橫式 AMOLED 版面的原生 Android 儀表板
- Python 3.13 本機 Bridge、Dashboard JSON、Server-Sent Events 與 actions API
- Codex 生命週期 Hook 範例與全域 Hook 安裝程式
- 版本化的 AgentDeck Protocol v1 Schema 與範例

App 顯示專案、對話、狀態、經過時間、用量、模型歷史（同一模型的 effort 變體會自動合併並顯示較完整的名稱），以及支援的核准／拒絕操作。它會重連本機 Bridge，並在 USB 通道重建時保留最近一次已知的儀表板狀態。

## 前置需求

- Windows 10/11、Git 與 Python 3.13 以上
- 有效的 `JAVA_HOME` (JDK 17+) 或 Android Studio（含 JBR）、Android SDK Platform Tools，以及可啟用 USB 偵錯的 Android 手機
- 已在此電腦個別登入的 Codex Desktop 或 Codex CLI

不得提交或複製 `.env`、`.venv`、`.codex/hooks.json`、Android local properties、Codex Token 或其他本機機密資料。Bridge 必須維持在本機回送位址；未加入驗證與傳輸安全前，勿公開到 LAN。

## 複製與初次設定

```powershell
git clone <repository-url>
cd AgentDesk

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".\desktop-bridge[dev]"
```

在已連接的手機上建置、測試、安裝並啟動 App：

```powershell
.\Install-AgentDeckAndroid.ps1
```

此指令碼使用有效的 `JAVA_HOME` 環境變數（或 fallback 至 Android Studio JBR）與 `%LOCALAPPDATA%\Android\Sdk` 的 SDK，執行 Android 單元測試、建置 debug APK、以 ADB 安裝、設定反向通道並啟動 App。執行前請先開啟手機 USB 偵錯，並允許此電腦連線。

## 執行 Bridge 與 Android 裝置

啟動 Android-only 啟動器：

```powershell
.\Start-AgentDeckAndroid.ps1
```

它會啟動 ADB、設定 `adb reverse tcp:8765 tcp:8765`、監看 USB 重連、設定 `AGENTDECK_USB_ENABLED=0`、以此儲存庫的虛擬環境啟動 Bridge，並開啟 App。Bridge 持續綁定在 `127.0.0.1:8765`；手機無須連至 LAN。請使用 `Ctrl+C` 一併停止啟動器與監看程序。

若要手動啟動 Bridge，必須明確關閉 USB transport：

```powershell
$env:AGENTDECK_USB_ENABLED = "0"
agentdeck-bridge
Invoke-RestMethod http://127.0.0.1:8765/health
```

Debug APK 位於 `android-app\app\build\outputs\apk\debug\app-debug.apk`。本機 API 與 Android 架構請見 [docs/android.md](docs/android.md)。

## 設定 Codex Hooks

AgentDeck 使用官方 Codex 生命週期 Hooks，不使用終端機內容解析或輪詢。先複製專案範例，再在 Codex CLI 檢閱並信任：

```powershell
Copy-Item .\.codex\hooks.example.json .\.codex\hooks.json
codex
# 輸入：/hooks
```

若要監控所有專案，請在此儲存庫執行一次安裝程式：

```powershell
.\.codex\install-global-hooks.ps1
```

以 `/hooks` 信任產生的使用者層級 Hook，開啟新的 Codex 對話，並持續執行 Android 啟動器。請勿同時啟用全域及專案本機 Hooks，因為相符 Hooks 會同時執行。事件對應與核准行為請見 [docs/hooks.md](docs/hooks.md)。

## Bridge 設定

| 變數 | 預設值 | 用途 |
| --- | --- | --- |
| `AGENTDECK_HOST` | `127.0.0.1` | 本機 Hook HTTP 監聽位址 |
| `AGENTDECK_PORT` | `8765` | 本機 Hook HTTP 連接埠 |
| `AGENTDECK_BRIDGE_URL` | `http://127.0.0.1:8765` | Hook 用戶端目的位址 |
| `AGENTDECK_APPROVAL_TIMEOUT` | `300` | Android 核准等待秒數 |
| `AGENTDECK_HOOK_TIMEOUT` | `310` | Hook HTTP 用戶端逾時秒數 |
| `AGENTDECK_USB_ENABLED` | `0` | Android-only 必填；避免開啟 ESP32／COM 埠 |
| `AGENTDECK_ANTIGRAVITY_CLI` | `agy` | 選用的用量更新 CLI 執行檔 |

若 Bridge 無法使用或核准逾時，Hooks 會 fail-open，Codex 仍會顯示原有的核准 UI。

## 開發與驗證

```powershell
.\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
.\.venv\Scripts\ruff.exe check desktop-bridge
.\.venv\Scripts\ruff.exe format --check desktop-bridge
.\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
git diff --check
```

請見 [CONTRIBUTING.md](CONTRIBUTING.md)、[docs/development.md](docs/development.md)、[docs/architecture.md](docs/architecture.md) 與 [docs/protocol.md](docs/protocol.md)。歷史 MVP 發行紀錄保留在 [docs/releases/v0.1.0.md](docs/releases/v0.1.0.md)。

## 授權

AgentDeck 採用 [GNU GPL v3](LICENSE) 授權。
