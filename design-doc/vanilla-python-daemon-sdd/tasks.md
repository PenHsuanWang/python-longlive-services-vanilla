# 實作與驗證任務清單 (Execution & Validation Tasks)
# 服務名稱：Vanilla Python Long-Lived Daemon

> [!NOTE]
> 本文件定位為 SDD 體系的 **「任務拆解清單 (Tasks)」**，聚焦於「怎麼分步落地 (Steps)」。
>
> 🤖 **AI Agent 執行規則（必須遵守）**：
> 1. 在開始任何任務前，必須確認 `requirements.md` 的 **Open Questions 中所有 `[ ]` 項目已歸零**。
> 2. 每次只能執行**一個 Task**，且修改範圍**嚴格限制**在 `代碼修改範圍` 所列的路徑內。
> 3. 每個 Task 完成後，必須執行 `完成證明 (DoD)` 中的命令，並將輸出結果完整回報給使用者，方可標記為完成。
> 4. 若發現需要修改超出 Scope 的檔案，必須先停下來向使用者說明原因並取得明確許可。

> [!CAUTION]
> **前置檢查**：確認 `requirements.md` 中 Q3（單一 vs 多 Handler）已有決議，再開始 Task-04。

---

## 任務看板與進度

- `[ ]` **Task-01**：專案骨架、uv 環境初始化與 Ruff 配置
- `[ ]` **Task-02**：配置模型 (`Settings`) 與 Fail-Fast 啟動驗證
- `[ ]` **Task-03**：Domain 層 — 資料模型 (`JobPayload`, `JobStatus`) 與 Port 抽象介面
- `[ ]` **Task-04**：Application 層 — Handler 骨架、Registry 與業務邏輯接口
- `[ ]` **Task-05**：Infrastructure 層 — `asyncio.Queue` Adapter 與 `HealthWriter` Adapter
- `[ ]` **Task-06**：Application 層 — `WorkerRunner`（Loop、Semaphore、異常屏障、重試）
- `[ ]` **Task-07**：Application 層 — `AppContainer`（資源生命週期管理與依賴注入）
- `[ ]` **Task-08**：Entrypoint (`main.py`) — Signal Handler 與啟動流程整合
- `[ ]` **Task-09**：整合測試 — 優雅停機 (SIGTERM) 端對端驗證

---

## 詳細任務規約

### Task-01：專案骨架、uv 環境初始化與 Ruff 配置
* **關聯規格場景**：整體架構前置（無直接 REQ 對應）
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `pyproject.toml`
  * `uv.lock`（自動生成，不手動編輯）
  * `.python-version`
  * `ruff.toml` 或 `pyproject.toml` 中的 `[tool.ruff]` 區塊
  * `.gitignore`
  * `my_daemon/` 目錄結構（建立空的 `__init__.py` 與空目錄）
* **需要補充的測試驗證 (Verifications)**：
  * 執行 `uv run python --version`，確認 Python 版本 ≥ 3.12。
  * 執行 `uv run ruff check .`，確認無靜態檢查錯誤。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run python --version   # 預期輸出：Python 3.12.x
  uv run ruff check .       # 預期輸出：All checks passed.
  uv run ruff format --check .  # 預期輸出：All files are well-formatted.
  ```
* **前置依賴**：無。

---

### Task-02：配置模型 (`Settings`) 與 Fail-Fast 啟動驗證
* **關聯規格場景**：REQ-001_配置驗證與 Fail-Fast 啟動
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/config/settings.py`
  * `my_daemon/config/__init__.py`
  * `tests/unit/test_settings.py`
* **需要補充的測試驗證 (Verifications)**：
  * 情境一（Fail-Fast）：清除所有環境變數，確認 `Settings()` 初始化時對**有格式要求的欄位**引發 `ValidationError`。
  * 情境二（成功）：設置所有必要環境變數，確認 `Settings()` 初始化成功，且所有欄位值符合 `design.md` 第 2.3 節的定義。
  * 情境三（邊界值）：`queue_concurrency=0` 應引發 `ValidationError`（違反 `ge=1`）。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/config/ tests/unit/test_settings.py
  uv run pytest tests/unit/test_settings.py -v --tb=short
  ```
  *預期：所有測試 PASSED，`test_settings.py` 覆蓋率 100%。*
* **前置依賴**：Task-01。

---

### Task-03：Domain 層 — 資料模型與 Port 抽象介面
* **關聯規格場景**：design.md 第 2.1、2.2 節（Interface Contracts）
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/domain/models.py`
  * `my_daemon/domain/ports.py`
  * `my_daemon/domain/__init__.py`
  * `tests/unit/test_models.py`
* **需要補充的測試驗證 (Verifications)**：
  * `JobPayload` 驗證：給定合法的資料字典，應成功建立實例；給定 `task_type="unknown"`，應引發 `ValidationError`。
  * Port 驗證：確認 `QueuePort` 與 `HealthWriterPort` 為 ABC（Abstract Base Class），不可直接實例化（會引發 `TypeError`）。
  * `job_id` 最小長度驗證：給定 `job_id=""`（空字串），應引發 `ValidationError`。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/domain/ tests/unit/test_models.py
  uv run pytest tests/unit/test_models.py -v --tb=short --cov=my_daemon/domain --cov-report=term-missing
  ```
  *預期：所有測試 PASSED，Domain 層覆蓋率 100%（Domain 層無 I/O，應達到完全覆蓋）。*
* **前置依賴**：Task-01。

---

### Task-04：Application 層 — Handler 骨架、Registry 與業務邏輯接口
* **關聯規格場景**：REQ-002_任務拉取、處理與狀態流轉
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/application/handlers/base.py`
  * `my_daemon/application/handlers/registry.py`
  * `my_daemon/application/handlers/__init__.py`
  * `tests/unit/test_handlers.py`

> [!IMPORTANT]
> 確認 `requirements.md` Q3 已有決議後再開始本任務。

* **需要補充的測試驗證 (Verifications)**：
  * Handler Happy Path：建立一個 `MockHandler`，給定合法 `JobPayload`，確認 `handle()` 被呼叫並正常返回。
  * Handler Unrecoverable Error：建立一個 `RaisingHandler`（拋出 `ValueError`），確認異常正確傳播至 Runner。
  * Registry 路由：確認已知 `task_type` 可正確解析到對應 Handler；未知 `task_type` 應引發 `NotImplementedError`。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/application/handlers/ tests/unit/test_handlers.py
  uv run pytest tests/unit/test_handlers.py -v --tb=short --cov=my_daemon/application/handlers --cov-report=term-missing
  ```
  *預期：所有測試 PASSED，Handler 層覆蓋率 ≥ 95%。*
* **前置依賴**：Task-03。

---

### Task-05：Infrastructure 層 — Queue Adapter 與 HealthWriter Adapter
* **關聯規格場景**：REQ-004_基於磁碟檔案的 Liveness 健康檢查；design.md ADR-001、ADR-002
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/infrastructure/adapters/memory_queue.py`
  * `my_daemon/infrastructure/adapters/health_writer.py`
  * `my_daemon/infrastructure/adapters/__init__.py`
  * `tests/unit/test_health_writer.py`
* **需要補充的測試驗證 (Verifications)**：
  * `MemoryQueueAdapter`：確認 `put()` 後可 `get()` 取回相同的 `JobPayload`；確認 `put_dlq()` 後任務從主佇列移出。
  * `DiskHealthWriter`：呼叫 `touch()` 後，確認 `health_file_path` 的 mtime 與 `time.time()` 差距在 1 秒內；確認目標路徑不存在時，`touch()` 會自動建立檔案。
  * Port 合規：確認兩個 Adapter 均為各自 Port 的合法子類別（`isinstance` 檢查通過）。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/infrastructure/ tests/unit/test_health_writer.py
  uv run pytest tests/unit/test_health_writer.py -v --tb=short --cov=my_daemon/infrastructure/adapters --cov-report=term-missing
  ```
  *預期：所有測試 PASSED，Adapter 覆蓋率 ≥ 95%。*
* **前置依賴**：Task-03。

---

### Task-06：Application 層 — WorkerRunner（Loop、Semaphore、異常屏障、重試）
* **關聯規格場景**：REQ-002_任務拉取、處理與狀態流轉；design.md 第 1.3 節（時序圖）與第 3 節（狀態機）
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/application/runner.py`
  * `my_daemon/application/__init__.py`
  * `tests/unit/test_worker_runner.py`
* **需要補充的測試驗證 (Verifications)**：
  * **Happy Path**：使用 Mock Queue 與 Mock Handler，確認任務被拉取、Handler 被呼叫、`health_writer.touch()` 被呼叫。
  * **可恢復異常重試**：Handler 拋出 `ConnectionError`，確認在 `max_retry_attempts` 次後任務進入 DLQ，Loop 繼續運行不崩潰。
  * **不可恢復異常直接 DLQ**：Handler 拋出 `ValueError`，確認任務直接進入 DLQ，不進行重試（attempt 仍為 0 時即失敗）。
  * **Semaphore 上限**：設置 `queue_concurrency=1`，同時提交 3 個任務，確認在任何時刻執行中的任務數不超過 1。
  * **停機信號**：呼叫 `runner.shutdown()`，確認 `_is_running` 設為 `False`，Loop 在當前任務完成後退出。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/application/runner.py tests/unit/test_worker_runner.py
  uv run pytest tests/unit/test_worker_runner.py -v --tb=short --cov=my_daemon/application/runner --cov-report=term-missing
  ```
  *預期：所有測試 PASSED，`runner.py` 覆蓋率 ≥ 95%（含異常分支）。*
* **前置依賴**：Task-04、Task-05。

---

### Task-07：Application 層 — AppContainer（資源生命週期管理）
* **關聯規格場景**：design.md 第 1.2 節（組成視角）；REQ-001（啟動流程）
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/application/container.py`
  * `tests/unit/test_container.py`
* **需要補充的測試驗證 (Verifications)**：
  * `initialize()` 正常流程：確認 `initialize()` 後，`container.queue` 與 `container.health_writer` 均為非 None。
  * `close()` 正常流程：確認 `close()` 後資源被正確釋放（對 Mock Adapter 的 `close()` 方法呼叫進行斷言）。
  * 冪等性：連續呼叫 `close()` 兩次不應拋出異常。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/application/container.py tests/unit/test_container.py
  uv run pytest tests/unit/test_container.py -v --tb=short --cov=my_daemon/application/container --cov-report=term-missing
  ```
  *預期：所有測試 PASSED，`container.py` 覆蓋率 ≥ 95%。*
* **前置依賴**：Task-06。

---

### Task-08：Entrypoint — Signal Handler 與啟動流程整合
* **關聯規格場景**：REQ-003_優雅停機 (Graceful Shutdown)；design.md 第 1.3 節（時序圖）
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `my_daemon/infrastructure/signal_handler.py`
  * `my_daemon/main.py`
  * `tests/unit/test_signal_handler.py`
* **需要補充的測試驗證 (Verifications)**：
  * Signal Handler：確認 `register()` 後，向當前進程發送 `signal.SIGTERM`，`shutdown_event` 的 `set()` 方法被呼叫。
  * `main.py` 啟動流程（使用 Mock）：以單元測試驗證 `main()` 函數依序呼叫 `container.initialize()`、`runner.run()`，以及在 `runner.run()` 返回後呼叫 `container.close()`。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run ruff check my_daemon/infrastructure/signal_handler.py my_daemon/main.py tests/unit/test_signal_handler.py
  uv run pytest tests/unit/test_signal_handler.py -v --tb=short
  # 執行完整的單元測試套件（確認無回歸）
  uv run pytest tests/unit/ -v --tb=short --cov=my_daemon --cov-report=term-missing
  ```
  *預期：所有單元測試 PASSED；整體 `my_daemon/` 覆蓋率 ≥ 95%。*
* **前置依賴**：Task-07。

---

### Task-09：整合測試 — 優雅停機 (SIGTERM) 端對端驗證
* **關聯規格場景**：REQ-003_優雅停機；REQ-004_健康標記更新
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `tests/integration/test_graceful_shutdown.py`
  * `tests/integration/__init__.py`
  * `tests/conftest.py`（若需要共用 Fixture）
* **需要補充的測試驗證 (Verifications)**：
  * **正常 SIGTERM 停機**：
    1. 使用 `subprocess.Popen` 啟動完整的服務進程（`python -m my_daemon.main`）。
    2. 確認健康標記檔案在 30 秒內被建立。
    3. 向進程發送 `SIGTERM`。
    4. 確認進程在 `GRACEFUL_TIMEOUT_SECONDS + 2` 秒內退出，且 Exit Code 為 `0`。
  * **健康標記 mtime 更新**：在正常運行的 5 秒內，確認健康標記檔案的 mtime 有被更新。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  uv run pytest tests/integration/test_graceful_shutdown.py -v --tb=short -s
  ```
  *預期：所有整合測試 PASSED，進程以 Exit Code `0` 退出，日誌包含 `"Service shutdown complete"`。*
* **前置依賴**：Task-08（所有單元測試通過後才可執行整合測試）。
