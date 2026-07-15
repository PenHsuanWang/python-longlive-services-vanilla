# Python 底層常駐服務技術設計書模板 (Python Long-Lived Service Detailed Design Specification Template)

> [!NOTE]
> 本模板專門針對 **Python 底層常駐服務 (Daemon / Long-Lived Background Service)** 的架構、生命週期管理與可觀測性設計。
> 
> **🤖 AI 協作與 SDD 撰寫原則 (AI-Driven SDD Guidelines)**
> 本文件定位為 SDD 體系三大核心文件中的 **「技術實作計畫 (Plan / Design)」**（聚焦於 How）。在撰寫與維護此文件時，請嚴格遵守以下原則以利於 AI Agent 協作：
> 1. **單一真理源 (Single Source of Truth)**：此文件是架構的唯一真理。所有的行為、業務邏輯與介面定義都必須記載於此。若需求變更，**必須先修改本文件，再由 AI 重新生成程式碼**。
> 2. **測試與驗證的雙向綁定 (Testability)**：無法自動驗證的規格就不是好規格，每項設計都必須伴隨明確的自動化驗證標準。

---

## 1. 服務架構與拓撲設計 (Service Architecture & Topology)

### 1.1 上下文視角 (Context Viewpoint)
描述本常駐服務在整體架構中的上下游依賴關係與邊界（如資料庫、訊息佇列、健康檢查監控器等）。
```mermaid
graph TD
    Monitor[K8s / 外部監控系統] -->|Liveness/Readiness HTTP| Service[本 Python 常駐服務]
    Queue[(Message Queue / Redis)] -->|訂閱/拉取| Service
    Service -->|I/O 寫入| DB[(主資料庫 / TimescaleDB)]
    Service -->|推送指標| Prometheus[Prometheus / Grafana]
```

### 1.2 組成視角 (Composition Viewpoint)
描述服務進程內部的模組與依賴反轉結構：
* **Entrypoint (`main.py`)**：負責初始化組態、配置信號監聽器與啟動事件循環。
* **Application Context (`AppContainer`)**：統一管理資源生命週期與依賴注入。
* **Worker Loop / Runner**：核心非同步運行循環，負責接收並分發任務。
* **Adapters (基礎設施適配器)**：處理具體 I/O 實作（如 RedisAdapter、PostgresAdapter）。

---

## 2. 服務生命週期與優雅停機 (Service Lifecycle & Graceful Shutdown)

### 2.1 生命週期流程圖
```mermaid
sequenceDiagram
    autonumber
    participant OS as 作業系統 (K8s/Docker)
    participant Main as Entrypoint (main.py)
    participant Context as AppContainer
    participant Loop as WorkerRunner
    
    OS->>Main: 啟動進程 (Python main.py)
    Main->>Context: 1. 加載配置與驗證
    Main->>Main: 2. 註冊信號監聽器 (SIGTERM, SIGINT)
    Main->>Loop: 3. 啟動非同步事件循環
    
    OS->>Main: 發送關閉信號 (SIGTERM)
    Main->>Loop: 4. 標記停止接收新任務
    Loop->>Loop: 5. 等待當前執行中的任務完成 (或超時)
    Main->>Context: 6. 關閉連線池與釋放資源
    Main->>OS: 7. 進程安全退出 (Exit Code: 0)
```

### 2.2 優雅停機行為規約 (Shutdown Behaviors)
* **最大等待超時 (Graceful Timeout)**：例如 10 秒。若超過此時間，將強制關閉。
* **排空機制 (Draining)**：停止拉取新的消息佇列任務，僅將已進入記憶體的任務處理完畢。

---

## 3. 併發與任務管理 (Concurrency & Task Safety)

### 3.1 異步 Task 安全防禦限制
* **異常捕獲屏障 (Exception Barrier)**：每個背景 Loop 必須在最外層包含 `try...except Exception` 語句，捕獲所有非致命錯誤。
* **全域異常監聽 (Global Exception Handler)**：配置 `loop.set_exception_handler`，捕獲未被捕捉的 asyncio 異常。

### 3.2 併發節流與控制 (Rate Limiting & Throttle)
* **併發上限限制**：使用 `asyncio.Semaphore` 限制同時處理的底層非同步任務數。
* **重試機制**：最大重試次數 3 次，採用指數退避算法。

---

## 4. 任務與訊息契約驅動 (Interface & Contract-First)
> [!IMPORTANT]
> **介面與契約驅動**：先定義邊界，再填補內容。必須極度精確地定義模組間的輸入與輸出型別，讓 AI 在實作具體業務邏輯時不偏離軌道。

### 4.1 任務負載契約 (Task Payload Schema)
使用 JSON Schema 或 Pydantic Model 嚴格定義輸入契約。
```python
class JobPayload(BaseModel):
    job_id: str
    task_type: Literal["process_data", "send_email"]
    payload: dict
    created_at: datetime
```

### 4.2 嚴格的前置與後置條件 (Pre/Post-conditions)
針對關鍵處理邏輯，不可只寫 Happy Path，必須定義防禦性邊界：
* **前置條件 (Pre-conditions)**：執行此功能前，系統必須滿足什麼狀態？ [例如：Payload 中的 `user_id` 必須存在於資料庫，且帳戶狀態為 ACTIVE]
* **後置條件 (Post-conditions)**：執行成功後，系統狀態會發生什麼改變？ [例如：成功處理後，必須將 `task_execution_logs` 狀態更新為 SUCCESS，並發布一則完成事件]
* **異常處理 (Exception Handling)**：若失敗，應回傳什麼錯誤碼？ [例如：若 `user_id` 找不到，記錄 ERROR 級別日誌，狀態更新為 FAILED，不進行重試]

---

## 5. 任務狀態機與異常流轉 (Task State Machine)
```mermaid
stateDiagram-v2
    [*] --> PENDING : 任務進入 Queue
    PENDING --> RUNNING : Worker 拉取任務
    RUNNING --> SUCCESS : 處理成功
    RUNNING --> RETRYING : 遇到可恢復異常
    RETRYING --> RUNNING : 退避時間到達
    RETRYING --> FAILED : 達到最大重試次數
    RUNNING --> FAILED : 遇到不可恢復異常
    FAILED --> [*] : 移入 DLQ
```

---

## 6. 資料庫與數據模型設計 (Data Design) *(Optional)*
### 6.1 資料表變更 (DDL / Schema Changes)
```sql
CREATE TABLE task_execution_logs (
    id SERIAL PRIMARY KEY,
    job_id VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 7. 橫切關注點 (Cross-Cutting Concerns)
### 7.1 可觀測性 (Observability)
* **結構化日誌格式**：強制輸出 JSON 格式日誌，攜帶 `job_id` (Correlation ID)。
* **健康檢查探針**：提供 Liveness 與 Readiness 檢查。
* **效能指標**：暴露 Prometheus Metrics (如 `task_duration_seconds`)。

### 7.2 安全性與權限 (Security)
* 確保日誌脫敏，資料庫採用最小權限原則連線。

### 7.3 向下相容性與平滑發布 (Backward Compatibility)
* 新版代碼必須能正確處理佇列中尚未消費的舊版結構任務。

---

## 8. 配置與密鑰管理 (Configuration & Secrets)
* 必須從環境變數讀取，啟動階段驗證失敗則 **Fail-Fast** 退出。

---

## 9. 資料庫與連線生命週期 (Connection Pool)
* 配置快活檢測 (Keep-Alive)，在背景重連，並在進程關閉時優雅釋放。

---

## 10. 技術方案權衡與決策 (Architecture Decisions - MADR)
* **面臨的設計挑戰**：[...]
* **已評估的備選方案**：[...]
* **最終決策與原因**：[...]

---

## 11. 任務微小化與階梯式拆解 (Task Granularity)
> [!TIP]
> **任務拆解**：AI 的上下文視窗是有限的。必須將大型功能拆解成極小的、可獨立驗證的子任務。每個任務都要有明確的 Definition of Done (DoD)。

* [ ] **Task 1: 基礎設施與配置綁定**
  * **目標**：實作 `AppContainer` 與 Pydantic `Settings`。
  * **驗證方式**：單元測試驗證缺少環境變數時會引發 `ValidationError`。
* [ ] **Task 2: 非同步 Worker 循環與停機信號**
  * **目標**：實作 `WorkerRunner` 與 SIGTERM 監聽。
  * **驗證方式**：發送 SIGTERM 後，程式能印出 Graceful shutdown 日誌並在 10 秒內退出。
* [ ] **Task 3: 任務契約與業務邏輯實作**
  * **目標**：實作 `JobPayload` 驗證與核心處理邏輯。
  * **驗證方式**：給定錯誤的 Payload 結構，應觸發前置條件阻擋並記錄 FAILED。

---

## 12. 測試與驗證標準 (Testability)
* **驗證雙向綁定**：在功能模組旁直接寫明驗證標準。例如：「驗證方式：當輸入 A 時，必須預期輸出 B，且代碼覆蓋率須達到 100%」。
* **測試金字塔策略**：
  * **單元測試 (Unit Tests)**：針對 Payload 解析、狀態機流轉進行斷言。
  * **整合測試 (Integration Tests)**：驗證 Worker 能否正確拉取任務並寫入資料庫，確認 Interface 契約的準確性。
