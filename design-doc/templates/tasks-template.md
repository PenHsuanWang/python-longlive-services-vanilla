# 實作與驗證任務清單 (Execution & Validation Tasks) - [專案名稱/功能名稱]

> [!NOTE]
> 本文件定位為 SDD 體系的 **「任務拆解清單 (Tasks)」**，聚焦於「怎麼分步落地 (Steps)」。
>
> 🤖 **AI Agent 執行規則**：
> - 在開始任何任務前，必須先確認 `requirements.md` 的 **Open Questions 已全部歸零**。
> - 每次只能執行一個 Task，且修改範圍**嚴格限制**在 `代碼修改範圍` 所列的路徑內。
> - 每個 Task 完成後，必須執行 `完成證明 (DoD)` 中的驗證命令，並將結果回報給使用者。

> [!IMPORTANT]
> **原則三 — 任務微小化**：若發現某個任務過大（估計超過 1 小時），必須將其拆分為更細的子任務。
> **原則五 — 測試雙向綁定**：每個任務必須有對應的驗證命令，無法自動驗證的任務不是完整的任務。

---

## 任務看板與進度

- `[ ]` Task-01: [任務名稱 1]
- `[ ]` Task-02: [任務名稱 2]
- `[ ]` Task-03: [任務名稱 3]

---

## 詳細任務規約

### Task-01: [例如：基礎設施配置與 AppContainer 建立]
* **關聯規格場景**：[REQ-001_...]
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `src/config/settings.py`
  * `src/container.py`
  * `tests/unit/test_config.py`
* **前置條件 (Pre-conditions)**：
  * [例如：`.env.example` 文件中的所有必要環境變數已確認定義。]
* **需要補充的測試驗證 (Verifications)**：
  * 新增單元測試：驗證當缺少必要環境變數時，`Settings` 初始化會引發 `ValidationError`。
  * 新增單元測試：驗證所有環境變數正確時，`AppContainer` 可成功初始化。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  ruff check src/config/ src/container.py
  pytest tests/unit/test_config.py -v --tb=short
  ```
  *預期結果：所有 `ruff` 檢查通過，所有單元測試 PASSED。*
* **前置依賴**：無。

---

### Task-02: [例如：非同步 Worker 循環與優雅停機信號]
* **關聯規格場景**：[REQ-002_...]
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `src/worker/runner.py`
  * `src/worker/signal_handler.py`
  * `src/main.py`
  * `tests/unit/test_worker_runner.py`
* **前置條件 (Pre-conditions)**：
  * [例如：Task-01 已完成，`AppContainer` 可被正確初始化。]
* **需要補充的測試驗證 (Verifications)**：
  * 新增單元測試：驗證發送 `SIGTERM` 信號後，`is_running` 旗標正確設置為 `False`。
  * 新增整合測試：啟動服務後發送 `SIGTERM`，驗證進程能在 `GRACEFUL_TIMEOUT` 秒內安全退出，且 Exit Code 為 `0`。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  ruff check src/worker/ src/main.py
  pytest tests/unit/test_worker_runner.py -v --tb=short
  pytest tests/integration/test_graceful_shutdown.py -v --tb=short
  ```
  *預期結果：所有測試 PASSED，進程安全退出且日誌包含 "Graceful shutdown complete"。*
* **前置依賴**：Task-01。

---

### Task-03: [例如：任務契約驗證與業務邏輯實作]
* **關聯規格場景**：[REQ-001_... - 具體場景名稱]
* **代碼修改範圍 (Allowed Modification Scope)**：
  * `src/domain/models/job_payload.py`
  * `src/application/handlers/`
  * `tests/unit/test_job_payload.py`
  * `tests/unit/test_handlers.py`
* **前置條件 (Pre-conditions)**：
  * [例如：`design.md` 第 2.1 節中的 `JobPayload` 契約已確認最終版本，不再變更。]
* **需要補充的測試驗證 (Verifications)**：
  * 新增單元測試：**Happy Path** — 給定合法的 `JobPayload`，驗證業務邏輯執行成功且後置條件（資料庫寫入、狀態更新）均滿足。
  * 新增單元測試：**Edge Case** — 給定不合法的 `task_type`，驗證系統記錄 ERROR 日誌並更新狀態為 `FAILED`，且不進行重試。
* **完成證明 (Proof of Completion - DoD)**：
  ```bash
  ruff check src/domain/ src/application/
  pytest tests/unit/test_job_payload.py tests/unit/test_handlers.py -v --tb=short --cov=src/domain --cov=src/application --cov-report=term-missing
  ```
  *預期結果：所有測試 PASSED，代碼覆蓋率達 **95% 以上**。*
* **前置依賴**：Task-02。
