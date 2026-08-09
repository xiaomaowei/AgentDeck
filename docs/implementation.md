# AgentDeck Hybrid H5 當前的回合進度顯示

## Summary

- 採用 **React＋Vite＋TypeScript** 建立 H5 UI，封裝於 Android WebView；這個組合適合後續增加額度與設定頁，且 React 官方提供 Vite `react-ts` 建置方式。[React 官方建置指南](https://react.dev/learn/build-a-react-app-from-scratch)
- 保留原生 `AgentDeckService`、SSE、快取、通知、`adb reverse` 與操作 API；只替換手機畫面層。
- 顯示範圍為「目前回合」：使用者提問、階段性回覆、工具進度、確認要求及最終答案。
- 更新粒度為「階段即時」，不做逐字串流；不得新增終端解析、OCR 或持續 transcript 輪詢。
- 本 H5 Hybrid UI 方案已於 `codex/h5-hybrid-ui` 分支完成實作，並通過全套自動化測試與建置驗證。

## 公開介面與資料流

- 保留 `/api/v1/dashboard`、`/api/v1/events`、`/api/v1/actions`。
- 在既有 state payload 新增相容欄位 `current_turn`：

```text
current_turn
├─ id
├─ started_at
├─ prompt
└─ items[]
   ├─ id
   ├─ timestamp
   ├─ kind: commentary | tool | approval | final
   ├─ phase: running | completed | waiting | delivered
   ├─ label
   └─ content
```

- `UserPromptSubmit` 建立新回合並保存完整提問。
- `PreToolUse`、`PostToolUse`、`PermissionRequest` 先擷取尚未顯示的 commentary，再更新對應工具項目；同一工具的開始與完成合併，不產生兩筆雜訊。
- `Stop` 加入 `last_assistant_message` 作為最終答案並標記完成。
- 助理訊息與提問不可被工具事件淘汰；工具歷程最多保留最近 20 項，超過時只淘汰最舊工具項目。
- 過渡期保留 `recent_events`，確保 Bridge 與舊版 APK 相容。
- 所有內容維持本機傳輸、既有命令遮罩及長度限制。

## Implementation Tasks

### Task 1：Bridge 當前回合模型（已完成）

- **Routing：** agy Claude Sonnet 4.6。
- **Goal：** 建立可靠、可合併、可推送的目前回合資料。
- **Scope：** Bridge models、Codex adapter、state store、protocol/schema 與 Python tests。
- **Requirements：** 實作上述 Hook 對應、穩定事件 ID、工具開始／完成合併、commentary 去重、Stop 最終答案及保留策略。
- **Constraints：** 不輪詢 transcript；只能在生命週期 Hook 發生時讀取 Hook 提供的資料。不得破壞既有 action、usage、approval 與 `recent_events`。
- **Out of Scope：** H5 與 Android UI。
- **Acceptance Criteria：** 每個 Hook 後的 dashboard snapshot 都包含正確目前回合，並立即經既有 SSE 廣播。
- **Validation：** 180 項 Python pytest 測試全數通過（`desktop-bridge/tests`），Ruff 與 schema 驗證無誤。

### Task 2：React H5 對話介面（已完成）

- **Routing：** agy Gemini 3.6 Flash medium。
- **Goal：** 將目前原生儀表板改為可響應的 H5 對話介面。
- **Scope：** 新增 `web-ui`、Vite build、TypeScript types、React components 與前端測試。
- **Requirements：**
  - 保留現有 AMOLED Dark Ops 視覺、專案列表、狀態、額度 Header、核准／拒絕操作。
  - 對話區依序顯示提問、commentary、可收合工具活動及最終答案。
  - 新事件到達且畫面接近底部時自動捲動；使用者正在看舊內容時保持位置並顯示「N 筆新進度」。
  - 支援安全 Markdown 子集；禁止 raw HTML，外部連結不得在 WebView 內任意導航。
  - 直式／橫式共用同一套 DOM，以 CSS media query 調整。
- **Constraints：** 使用 npm lockfile；不預先實作額度詳情與設定頁。
- **Out of Scope：** 未確認的未來頁面、逐字動畫及遠端網站。
- **Acceptance Criteria：** 不需看電腦即可從手機辨識目前問題、最新階段、正在執行項目與最終答案。
- **Validation：** 5 個測試檔、33 項 Vitest 測試全數通過（`web-ui`），TypeScript typecheck、ESLint 與 Vite production build 通過。

### Task 3：Android WebView 與建置整合（已完成）

- **Routing：** agy Claude Sonnet 4.6。
- **Goal：** 安全地將 H5 UI 封裝進 APK，保留原生背景能力。
- **Scope：** MainActivity、WebView host、Gradle assets task、安裝腳本及必要 Android tests。
- **Requirements：**
  - 使用 `WebViewAssetLoader` 載入 APK 內建資源。
  - 原生 Service 繼續持有 SSE、SharedPreferences 快取與通知；Activity 將快取及即時 JSON 推送給 H5。
  - 使用具來源限制的 Web Message 通道傳送 `approve`、`reject`、`select_project`，不使用無來源隔離的通用 JavaScript interface。
  - 僅允許 app asset origin，阻擋外部導覽、檔案存取與不可信內容。
  - Vite bundle 產生至 Gradle generated assets，不提交 `dist` 或 `node_modules`。
  - `Install-AgentDeckAndroid.ps1` 檢查 Node/npm、執行 `npm ci`、H5 驗證與 APK 建置。
- **Constraints：** 不把 SSE 移到 JavaScript；App 退到背景時仍由原生 Service 接收狀態和發送通知。
- **Out of Scope：** 修改通知策略、Bridge 網路綁定位址或公開 LAN 存取。
- **Acceptance Criteria：** App 重啟與 adb reverse／Bridge 重連後可載入最後回合，恢復連線後繼續更新且 action 正常。
- **Validation：** 10 個測試套件、91 項 Android 單元測試全數通過（`testDebugUnitTest`），`assembleDebug` 與 `lintDebug` 建置成功。

## 整合驗收

已於 `codex/h5-hybrid-ui` 分支執行並通過下列自動化驗證與測試數據：

1. **Web UI (`web-ui`)**
   - `npm --prefix web-ui ci`
   - `npm --prefix web-ui run lint` (0 errors)
   - `npm --prefix web-ui run typecheck` (0 type errors)
   - `npm --prefix web-ui test -- --run` (**33 passed** across 5 test suites)
   - `npm --prefix web-ui run build` (Vite production bundle generated successfully)
   - `npm audit` 與 `npm audit --omit=dev` 均為 0 vulnerabilities。

2. **Desktop Bridge (`desktop-bridge`)**
   - `python -m pytest desktop-bridge\tests` (**180 passed**, 0 failures)

3. **Android App (`android-app`)**
   - `gradlew testDebugUnitTest assembleDebug lintDebug` (**91 unit tests passed** across 10 test suites; APK assemble and lint successful)

4. **一鍵安裝腳本 (`Install-AgentDeckAndroid.ps1`)**
   - 包含 Node/npm 檢查、`web-ui` 驗證、Gradle 資產同步與 APK 編譯全流程管道驗證。

### S23 實機驗證（已執行）

- 裝置：Samsung Galaxy S23，serial `RFCW607NEMH`。
- APK 以 `adb install -r` 安裝成功。
- 橫向與直向 H5 畫面均已視覺檢查；Header 未裁切，CODEX、ANTIGRAVITY、刷新時間與連線狀態完整顯示。
- Bridge 停止且 `adb reverse` 不存在時，畫面顯示「等待 Bridge」，並保留最後快取 dashboard。
- 乾淨重啟 `Start-AgentDeckAndroid.ps1` 後，`adb reverse`、SSE 與 H5 自動恢復，畫面顯示「本機在線」並持續更新。
- 在 H5 點擊「拒絕此操作」，Bridge 回傳 Codex `PermissionRequest` 的 `deny` 決策，訊息為 `Rejected from AgentDeck`。

### 未執行／範圍外

- 未做實體 USB 線拔插測試；驗證的是 `adb reverse` 移除、Bridge 停止與乾淨重啟。
- 未驗證 COM3 或 USB serial；本次 Android 驗收以 `AGENTDECK_USB_ENABLED=0` 執行。
- 未建立 commit、push、PR 或 release。
- 驗收使用的 Bridge 僅按需啟動，最終驗證後停止。

## Assumptions

- H5 技術固定為 React＋Vite＋TypeScript；套件版本已鎖定於 `web-ui/package-lock.json`。
- 顯示目前回合，不保存完整歷史對話。
- 階段即時是正式成功標準；逐字串流不在本次範圍。
- 額度詳情頁、Agent 篩選與震動設定留待後續獨立需求。
- 本 H5 Hybrid UI 方案已於 `codex/h5-hybrid-ui` 分支全數完成實作與自動化測試驗證。
