# 系統行為規格書 (System Behavioral Specification)
# 服務名稱：Vanilla Python Long-Lived Daemon

> [!NOTE]
> 本文件定位為 SDD 體系的 **「功能規格書 (Spec / Requirements)」**，聚焦於描述「系統要做什麼 (What)」。
> 依照 **Single Source of Truth** 原則：若業務邏輯有任何變更，必須先修改本文件，再由 AI 重新生成程式碼。

---

## 1. 業務背景與核心價值

* **背景描述**：本服務是一個**純 Python 底層常駐進程 (Daemon)**，設計目標是在無任何 Web 框架的前提下，提供一個穩定、可靠、低資源佔用的非同步背景任務處理核心骨架。它從任務佇列（`asyncio.Queue` 或 Redis Streams）持續拉取任務，執行業務邏輯，並將結果寫入儲存層。
* **核心價值/目標**：
  * 建立一個對 K8s/Docker 友好的常駐進程骨架，能安全響應 SIGTERM 並優雅關閉。
  * 最小化外部依賴，不引入任何 Web 協定（HTTP/HTTPS），保持進程的輕量性與穩定性。
  * 所有行為必須可透過自動化測試驗證，達到 95% 以上的代碼覆蓋率。

---

## 2. 影響範圍與非目標 (Goals & Non-Goals)

* **關聯子系統 / 服務**：
  * 本服務（Worker Daemon 進程）
  * 任務佇列（`asyncio.Queue` 內部佇列 或外部 Redis Streams）
  * 選用：外部資料庫（透過 Adapter Port 抽象）
  * 外部監控系統（透過磁碟健康標記檔案讀取 mtime）

* **目標 (Goals)**：
  * **G1**：支援配置驅動的服務啟動，缺少任何必要配置則 Fail-Fast 退出。
  * **G2**：支援非同步多工任務拉取與處理，並具備併發上限控制（Semaphore）。
  * **G3**：支援可恢復異常的指數退避重試，以及不可恢復異常的任務 Dead Letter 處理。
  * **G4**：支援 SIGTERM/SIGINT 優雅停機，確保當前任務完成後才退出。
  * **G5**：支援基於磁碟健康標記檔案的 Liveness 檢查，無須開啟任何 HTTP Port。

* **非目標 (Non-Goals)**：
  * **NG1**：不提供任何 HTTP/HTTPS API 端點（無 REST API、無 WebSocket）。
  * **NG2**：不包含任何 Web 框架（FastAPI、Flask 等）。
  * **NG3**：不暴露 Prometheus HTTP Metrics 端點；可觀測性透過結構化 JSON 日誌實現。
  * **NG4**：不實作具體業務領域邏輯（如訂單處理、影像辨識）；本服務僅提供骨架框架。
  * **NG5**：不管理任務的持久化排程（Cron scheduling）；任務由外部系統投遞至佇列。

---

## 3. 可驗證之系統行為規約 (Behavioral Requirements)

> [!NOTE]
> 使用 Gherkin (Given-When-Then) 語法撰寫具體業務場景。
> **原則四**：每個 Requirement 必須包含 Happy Path 以外的異常與臨界情境。

---

### Requirement: REQ-001_配置驗證與 Fail-Fast 啟動
系統 SHALL 具備在啟動階段驗證所有必要配置的能力，並在配置不完整時立即中止啟動。

#### Scenario: 正常啟動（所有必要環境變數已設置）
* **GIVEN** 所有必要的環境變數（如 `QUEUE_CONCURRENCY`、`GRACEFUL_TIMEOUT_SECONDS`）均已正確設置
* **WHEN** 服務進程啟動（`python main.py`）
* **THEN** 系統 SHALL 成功初始化 `AppContainer`，輸出 JSON 格式的 INFO 日誌 `{"message": "Service starting"}`
* **AND** 系統 SHALL 啟動 Worker 循環並開始拉取任務

#### Scenario: 配置缺失時 Fail-Fast（必要環境變數缺失）
* **GIVEN** 必要的環境變數 `QUEUE_CONCURRENCY` 未被設置
* **WHEN** 服務進程啟動（`python main.py`）
* **THEN** 系統 SHALL 輸出 JSON 格式的 CRITICAL 日誌，明確指出缺失的欄位名稱
* **AND** 系統 SHALL 以 Exit Code **`1`** 立即退出，不得進入任何 Worker Loop

#### 前置條件 (Pre-conditions)
* `Settings` 類別已使用 `pydantic-settings` 定義所有必要欄位（標記為無預設值的欄位）。

#### 後置條件 (Post-conditions)
* 正常啟動：`AppContainer` 中所有資源（連線池等）已完成初始化，服務處於 Ready 狀態。
* Fail-Fast：進程以 Exit Code `1` 退出，系統不遺留任何未關閉的資源或連線。

#### 異常處理 (Exception Handling)
* 若環境變數格式錯誤（如期望 `int` 卻收到 `"abc"`），行為與「配置缺失」相同：記錄 CRITICAL 日誌並以 Exit Code `1` 退出。

---

### Requirement: REQ-002_任務拉取、處理與狀態流轉
系統 SHALL 具備從任務佇列持續拉取任務、驗證 Payload 格式、執行業務邏輯並更新任務狀態的能力。

#### Scenario: 成功處理合法任務（Happy Path）
* **GIVEN** Worker 循環正在運行，且佇列中存在一個合法的 `JobPayload`（`job_id` 格式正確、`task_type` 為已知類型）
* **WHEN** Worker 從佇列拉取到該任務
* **THEN** 系統 SHALL 輸出 INFO 日誌 `{"message": "Task started", "job_id": "..."}`
* **AND** 系統 SHALL 執行對應的 Handler 業務邏輯
* **AND** 系統 SHALL 在完成後輸出 INFO 日誌 `{"message": "Task completed", "job_id": "...", "status": "SUCCESS"}`
* **AND** 系統 SHALL 更新健康標記檔案的 mtime

#### Scenario: 不合法 Payload 的不可恢復失敗
* **GIVEN** 佇列中存在一個 Payload 的 `task_type` 為未知值（如 `"unknown_type"`）
* **WHEN** Worker 從佇列拉取到該任務
* **THEN** 系統 SHALL 輸出 ERROR 日誌 `{"message": "Invalid payload", "job_id": "...", "error": "..."}`
* **AND** 系統 SHALL 將此任務移入 Dead Letter 佇列（DLQ），**不進行重試**
* **AND** 系統 SHALL 繼續處理下一個任務，不中斷 Worker Loop

#### Scenario: 可恢復異常（下游暫時不可達）的重試流轉
* **GIVEN** 一個合法任務正在處理中，但下游依賴（如資料庫連線）暫時不可用
* **WHEN** Handler 執行時拋出 `ConnectionError` 或類似的可恢復異常
* **THEN** 系統 SHALL 輸出 WARNING 日誌並記錄當前重試次數
* **AND** 系統 SHALL 依照指數退避算法等待（$T_{retry} = 2^{attempt} \times 1.0s$）後重新嘗試
* **AND** 若連續失敗達到 3 次，系統 SHALL 記錄 ERROR 日誌並將任務移入 DLQ
* **AND** 系統 SHALL 繼續處理下一個任務，不中斷 Worker Loop

#### 前置條件 (Pre-conditions)
* `JobPayload` 的 Pydantic Model 已在 `design.md` 的契約定義章節中確認最終結構。
* `task_type` 的所有合法值已在 `Literal[...]` 中窮舉定義，不允許出現開放式字串。

#### 後置條件 (Post-conditions)
* 任務成功：健康標記檔案 mtime 已更新；選用的儲存層已寫入結果。
* 任務失敗（不可恢復）：任務進入 DLQ；Worker Loop 持續運行，不受影響。
* 任務重試失敗（達到上限）：任務進入 DLQ；相關日誌包含完整的錯誤鏈（error chain）。

#### 異常處理 (Exception Handling)
* 可恢復異常（`ConnectionError`、`TimeoutError`）→ 觸發指數退避重試。
* 不可恢復異常（`ValidationError`、`ValueError`、`KeyError` 等業務邏輯錯誤）→ 直接進入 DLQ，不重試。
* 任何 `BaseException`（如 `KeyboardInterrupt`）→ 向上傳播，觸發優雅停機流程。

---

### Requirement: REQ-003_優雅停機 (Graceful Shutdown)
系統 SHALL 具備在收到 SIGTERM 或 SIGINT 信號後，安全完成當前任務並釋放所有資源的能力。

#### Scenario: 正常的 SIGTERM 優雅停機
* **GIVEN** 服務正在運行中，且有部分任務正在被處理
* **WHEN** 作業系統（K8s/Docker）發送 `SIGTERM` 信號
* **THEN** 系統 SHALL 立即停止從佇列拉取新任務（Draining 開始）
* **AND** 系統 SHALL 等待所有**已在記憶體中**的任務完成處理（或等待超時）
* **AND** 系統 SHALL 依序關閉所有連線池與外部資源
* **AND** 系統 SHALL 輸出 INFO 日誌 `{"message": "Service shutdown complete"}` 並以 Exit Code **`0`** 退出

#### Scenario: 優雅停機超時（任務處理時間超過 GRACEFUL_TIMEOUT_SECONDS）
* **GIVEN** 服務收到 SIGTERM，且有一個任務已超過 `GRACEFUL_TIMEOUT_SECONDS` 秒仍未完成
* **WHEN** 超時計時器觸發
* **THEN** 系統 SHALL 強制取消未完成的任務（`asyncio.Task.cancel()`）
* **AND** 系統 SHALL 輸出 WARNING 日誌 `{"message": "Graceful timeout exceeded, forcing shutdown"}`
* **AND** 系統 SHALL 以 Exit Code **`0`** 退出（不應以非零碼退出，避免 K8s 錯誤解讀）

#### 前置條件 (Pre-conditions)
* `GRACEFUL_TIMEOUT_SECONDS` 環境變數已正確配置（預設值：`10`）。
* Signal Handler 已在 `asyncio.run()` 啟動前完成註冊。

#### 後置條件 (Post-conditions)
* 所有資料庫連線與外部資源已正確釋放（`await pool.close()`）。
* 進程不遺留任何 dangling connection 或未完成的 I/O 操作。

---

### Requirement: REQ-004_基於磁碟檔案的 Liveness 健康檢查
系統 SHALL 具備透過更新磁碟健康標記檔案的 mtime，向外部監控系統表達自身 Liveness 狀態的能力。

#### Scenario: 服務正常運行時，持續更新健康標記
* **GIVEN** 服務的 Worker Loop 正在正常運行
* **WHEN** 每次 Worker Loop 成功完成一個任務或完成一個空輪詢等待週期
* **THEN** 系統 SHALL 以 `HEALTH_FILE_PATH` 環境變數指定的路徑，`touch` 更新該檔案的 mtime

#### Scenario: 外部監控系統校驗 Liveness 失敗
* **GIVEN** 外部監控腳本校驗健康標記檔案的 mtime，發現距離上次更新已超過閾值（如 60 秒）
* **WHEN** K8s Liveness Probe 執行 `check_health.sh`
* **THEN** 外部腳本 SHALL 以 Exit Code `1` 退出，觸發 K8s 重啟 Pod（此行為由外部腳本實現，不在本服務範疇內）

#### 前置條件 (Pre-conditions)
* `HEALTH_FILE_PATH` 環境變數已設置，且服務進程對該路徑具有寫入權限。
* 若路徑不存在，服務在啟動時應自動建立該檔案。

#### 後置條件 (Post-conditions)
* 健康標記檔案存在，且 mtime 不超過允許的最大間隔（由外部監控決定，與本服務無關）。

---

## 4. 遺留與開放性問題 (Open Questions)

> [!CAUTION]
> **在此區塊所有問題歸零前，開發團隊與 AI Agent 絕對不能動工編寫底層程式碼！**

* [x] **Q1**：任務佇列採用 `asyncio.Queue`（純記憶體）還是 Redis Streams（持久化）？
  * *負責人*：架構師
  * *決議*：**預設採用 `asyncio.Queue`（零外部依賴）**；Redis Streams Adapter 作為可選的基礎設施適配器提供，由使用者按需替換，不影響 Domain 層。

* [x] **Q2**：健康標記檔案路徑是否應有預設值？
  * *負責人*：DevOps
  * *決議*：預設值為 `/tmp/service_healthy`，可透過 `HEALTH_FILE_PATH` 環境變數覆蓋。

* [ ] **Q3**：是否需要同時支援多個 `task_type` Handler，還是只支援單一 Handler 的骨架？
  * *負責人*：開發負責人
  * *當前狀態*：討論中（結論會影響 Handler Registry 的設計）

---

## 5. 驗證標準 (Testability)

| Requirement | 驗證命令 | 測試類型 | 驗收標準 |
| :--- | :--- | :--- | :--- |
| REQ-001 | `pytest tests/unit/test_settings.py -v` | 單元測試 | 缺失環境變數 → `ValidationError`；完整環境變數 → 初始化成功 |
| REQ-002 | `pytest tests/unit/test_worker_runner.py tests/unit/test_handlers.py -v` | 單元測試 | 覆蓋率 ≥ 95%；Happy Path、DLQ、重試三條路徑均有斷言 |
| REQ-003 | `pytest tests/integration/test_graceful_shutdown.py -v` | 整合測試 | SIGTERM 後進程在 `GRACEFUL_TIMEOUT_SECONDS + 2s` 內以 Exit Code `0` 退出 |
| REQ-004 | `pytest tests/unit/test_health_writer.py -v` | 單元測試 | 呼叫健康更新後，檔案 mtime 與 `time.time()` 差距在 1 秒內 |
