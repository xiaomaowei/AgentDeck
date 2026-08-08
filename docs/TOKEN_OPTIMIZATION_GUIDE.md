# AgentDeck 專案 Token 與資源消耗優化指南

本指南旨在說明 AgentDeck / AgentDesk 專案中關於模型 Context Token、工具輸出、Hook I/O 與背景程序資源消耗之分析、量測方法與優化規範。

---

## 1. 概念與資源分類

在評估 Agent 操作效能與資源消耗時，必須明確區分以下四種不同維度的指標，切勿將位元組（Bytes）直接等同於 Token：

1. **模型 Context Token**：
   - 指實際送入 LLM 上下文視窗的 Token 數量。
   - 來源主要為對話紀錄、系統提示、工具呼叫請求與工具傳回給模型的內容（Tool Call Response / Output）。
   - **Hook 影響**：Codex 執行 Hook 時，只有當 Hook 回傳給 Codex 並經由 Codex 寫入 model-visible output / `additionalContext` 的內容，才會直接增加模型 Context Token。本專案之 Client Hook (`hook.py`) 一般僅回傳 `{}` 或 `null`，因此 Hook 通訊主要消耗本機網絡 IPC 與序列化開銷。
2. **工具輸出與位元組/行數 (Tool Output Bytes / Lines)**：
   - 包含 `run_command` (如 Gradle, PlatformIO, pytest)、`view_file` 或搜尋工具在本機產生的 raw stdout / stderr。
   - 若大量 stdout 被模型直接讀取，將轉化為 Context Token。
3. **Hook I/O 傳輸位元組 (Hook Request Bytes)**：
   - Codex 透過 stdin 傳給 `hook.py` 並轉發至 Bridge `/api/v1/hooks/codex` 的 JSON Payload 大小。
   - **PostToolUse** 的實際欄位名稱為 `tool_response`（非 `tool_output`）。
4. **CPU / 記憶體開銷 (CPU / Memory Overhead)**：
   - 本機背景程序（如 ConPTY 隱藏終端機輪詢 `agy` 配額）所消耗的記憶體與 CPU 資源。

---

## 2. 核心架構與選擇說明

### 2.1 搜尋排除規範
- 專案程式碼搜尋過濾（如 `ripgrep` / `rg` / `grep_search`）早已由標準 `.gitignore` 排除 `firmware/.pio/`、`android-app/app/build/`、`.venv/`、`.gradle/` 等巨型快取目錄。
- 無需在根目錄額外維護重複的 `.ignore` 或 `.rgignore`。

### 2.2 Hook 通配符保留 (`matcher = "*"`)
- 在 `.codex/hooks.json` 中，`PreToolUse` 與 `PostToolUse` 維持 `"matcher": "*"`。
- **設計考量**：AgentDeck 本機 Dashboard 需要全量的工具生命週期事件（包含進度更新與步驟解析）以提供即時狀態顯示。
- **Payload 精簡機制**：為了避免大檔案或指令輸出巨型 Payload 導致 Bridge HTTP 傳輸過載，`hook.py` 在轉發前會主動裁切：
  - **PostToolUse**：僅在 `hook_event_name == PostToolUse` 時移除實際欄位 `tool_response`（不處理未定義的 `tool_output`），保留 `_tool_response_omitted: true` 與原始位元組大小。
  - **tool_input 投影**：小型事件原樣保留完整欄位（包含 extra args）；僅當 payload JSON 編碼後超過 60 KiB 上限時，才進行欄位投影（保留 command、description、path、file_path、plan 等核心欄位），對 command 與字串設適當上限，並保留 `agy --model` 偵測與 `update_plan` 步驟。
  - **安全轉送上限**：限制 payload 位元組大小 <= 60 KiB。若超限則使用結構化 fallback，嚴禁 byte slicing 以避免產生無效 UTF-8 或 JSON。

### 2.3 ConPTY 有界緩衝 (Bounded Buffer)
- `AntigravityUsage._run_cli` 透過 hidden ConPTY 輪詢 `/usage`。
- 採用 `bounded_append` 對原始輸出維持有界緩衝（預設 128 KiB），避免 45 秒執行期間 memory / buffer 無限制成長。
- ConPTY 輸出為出帶（Out-of-band）背景配額快取，並不直接增加 LLM 模型 Context Token。

---

## 3. 可重現量測與 Benchmark 方法

為維持技術正確性，所有效能與 Token 評估均應使用以下可重現指令進行單機樣本量測，不得將掃描位元組數直接宣稱為 Token 數量：

```powershell
# 1. 量測搜尋效能、總搜尋檔案數、命中檔案數、elapsed ms、搜尋輸出 bytes 與 lines
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$results = rg --files-with-matches "UsageSnapshot" .
$sw.Stop()
$totalFiles = (rg --files . | Measure-Object).Count
$hitCount = ($results | Measure-Object).Count
$rawText = ($results -join "`n")
$bytes = [System.Text.Encoding]::UTF8.GetBytes($rawText).Length
$lines = ($results | Measure-Object -Line).Lines
Write-Host "Total searched files: $totalFiles"
Write-Host "Hit files: $hitCount"
Write-Host "Elapsed ms: $($sw.ElapsedMilliseconds) ms"
Write-Host "Output bytes: $bytes bytes, lines: $lines lines"

# 2. 實際呼叫 compact_payload 顯示 Raw 與 Compact Bytes (使用 repo-local Python)
.\.venv\Scripts\python.exe -c "
import json
from agentdeck_bridge.hook import compact_payload

sample_event = {
    'hook_event_name': 'PostToolUse',
    'session_id': 'bench_s1',
    'tool_name': 'view_file',
    'tool_input': {'path': 'test.py', 'extra_arg': 'keep'},
    'tool_response': {'content': 'A' * 1000000}
}
raw_bytes = json.dumps(sample_event, ensure_ascii=False).encode('utf-8')
compact_bytes = compact_payload(sample_event, raw_bytes=raw_bytes)

print(f'Raw payload bytes: {len(raw_bytes)} bytes')
print(f'Compact payload bytes: {len(compact_bytes)} bytes')
"
```

產出範例：
```text
Total searched files: 91
Hit files: 5
Elapsed ms: 248 ms
Output bytes: 208 bytes, lines: 5 lines
Raw payload bytes: 1000176 bytes
Compact payload bytes: 207 bytes
```

---

## 4. Repo-Root 靜音驗證與 Token 衛生規範

### 4.1 標準化 Quiet 驗證指令 (於專案根目錄執行)

- **Python / Desktop Bridge**:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest desktop-bridge\tests -q --tb=short
  ```
- **Firmware / PlatformIO**:
  ```powershell
  .\.venv\Scripts\pio.exe run -d firmware -s
  ```
- **Android**:
  ```powershell
  .\android-app\gradlew.bat -p android-app testDebugUnitTest assembleDebug lintDebug -q --console=plain
  ```
*註：若執行過程中遇到錯誤或需詳細診斷，只需移除 quiet 標誌 `-q` / `-s` 重新執行以取得完整 Verbose Log；Android 應保留 `--console=plain`，因為它不是 quiet flag 且可避免 ANSI/動態 console 輸出。*

### 4.2 跨工具 Token / 輸出衛生原則

1. **先定位、後讀取**：先使用 `rg` 等工具精確定位檔案與行號，僅讀取任務必要的程式片段或文件章節。
2. **避免載入無關大型檔案**：勿一次性讀取全量生成檔、中間快取檔或 `LICENSE` 等大型宣告文件，除非任務有明確需求。
3. **預設靜音輸出**：執行建置或測試指令時預設加上 quiet 參數，降低 stdout / stderr 資源膨脹。

---

## 5. 現況評估表

| 項目 | 優化機制 | Context Token 影響 | Hook / I/O 影響 | 記憶體 / 系統影響 | 驗證狀態 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **搜尋過濾** | 依賴既有 `.gitignore` 排除快取 | 降低非必要搜尋結果載入 | 無 | 減少無效磁碟讀取 | 已確認 (無需額外 ignore 檔) |
| **Hook Payload 精簡** | `compact_payload` 移除 `tool_response` 並限制 <= 60 KiB | 無直接影響 (僅降低 Bridge HTTP I/O / 避免 64 KiB 解析拒絕) | 降低本機 HTTP Payload 大小 | 避免 Bridge JSON 解析過載 | 單機測試通過 (通過 Focused Pytest) |
| **ConPTY 輪詢** | `bounded_append` 限制 128 KiB 緩衝區 | 無直接影響 (背景處理) | 無 | 避免 ConPTY 記憶體無上限成長 | 單機測試通過 (通過 Focused Pytest) |
| **指令靜音** | 標準化 quiet 建置與測試指令 | 減少錯誤排查時 log Context | 無 | 提升終端機回應效率 | 規範已建立 |
