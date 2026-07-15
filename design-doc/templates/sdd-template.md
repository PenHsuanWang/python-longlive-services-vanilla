# 詳細技術設計說明書 (Detailed Design Specification) - [專案名稱/功能名稱]

> [!NOTE]
> 本文件定位為 SDD 體系的 **「技術實作計畫 (Plan / Design)」**，聚焦於描述「系統要怎麼做 (How)」。
>
> 🤖 **AI 協作核心原則**：
> 1. **Single Source of Truth**：本文件是技術架構的唯一真理。若需求或技術決策有任何變更，必須先修改本文件，再由 AI 重新生成程式碼。
> 2. **Interface & Contract-First**：在撰寫本文件時，必須先精確定義所有模組間的輸入/輸出型別與 API 契約，再考慮內部實作細節。

---

## 1. 服務架構與多視角設計 (Architectural Views)
> 依循 IEEE 1016 與 ISO 42010 標準，從三個視角描述系統，隔離不同的技術關注點。

### 1.1 上下文視角 (Context Viewpoint)
描述本系統/模組與外部環境、第三方服務或上下游的邊界與交互關係。
```mermaid
graph TD
    Monitor[K8s / 外部監控系統] -->|Liveness/Readiness| Service[本服務]
    Queue[(訊息佇列 / Redis)] -->|訂閱/拉取| Service
    Service -->|I/O 寫入| DB[(主資料庫)]
    Service -->|推送指標| Prometheus[Prometheus / Grafana]
```

### 1.2 組成視角 (Composition Viewpoint)
描述服務進程內部的模組分解、職責劃分與依賴關係。
```mermaid
classDiagram
    class AppContainer {
        +config: Settings
        +db_pool: DatabasePool
        +initialize_resources() Async
        +close_resources() Async
    }
    class WorkerRunner {
        -app_context: AppContainer
        -is_running: bool
        +start_loop() Async
        +stop_loop() Async
    }
    class SignalHandler {
        +register_signals(loop, shutdown_event) void
    }
    WorkerRunner --> AppContainer : Dependency Injection
    Entrypoint ..> SignalHandler : Setup
    Entrypoint ..> WorkerRunner : Bootstraps
```

### 1.3 邏輯視角 (Logical Viewpoint)
關注系統內部的動態行為、控制流與數據流。
```mermaid
sequenceDiagram
    participant OS as 作業系統 (K8s/Docker)
    participant Main as Entrypoint
    participant Context as AppContainer
    participant Loop as WorkerRunner

    OS->>Main: 啟動進程
    Main->>Context: 1. 加載配置與驗證 (Pydantic Settings)
    Main->>Main: 2. 註冊信號監聽器 (SIGTERM, SIGINT)
    Main->>Loop: 3. 啟動非同步事件循環

    OS->>Main: 發送關閉信號 (SIGTERM)
    Main->>Loop: 4. 標記停止接收新任務
    Loop->>Loop: 5. 等待當前任務完成 (或超時)
    Main->>Context: 6. 關閉連線池與釋放資源
    Main->>OS: 7. 進程安全退出 (Exit Code: 0)
```

---

## 2. 介面與契約定義 (Interface Contracts)

> [!IMPORTANT]
> **原則二 — 介面與契約驅動**：先定義邊界，再填補內容。在此章節精確定義模組間的輸入/輸出型別，讓 AI 在實作業務邏輯時不偏離軌道。

### 2.1 任務負載契約 (Task Payload Schema)
使用 Pydantic Model 嚴格定義服務消費的任務格式（即服務的「輸入契約」）。
```python
class JobPayload(BaseModel):
    """
    定義從訊息佇列拉取的任務負載結構。

    :param job_id: 任務的唯一識別符，用作 Correlation ID。
    :param task_type: 任務類型，決定路由至哪個 Handler。
    :param payload: 任務所攜帶的具體資料。
    :param created_at: 任務的建立時間戳記（UTC）。
    """
    job_id: str
    task_type: Literal["process_data", "send_notification"]  # 更換為實際的任務類型
    payload: dict[str, Any]
    created_at: datetime
```

### 2.2 佇列與路由定義 (Queue & Routing)
* **來源 Queue/Topic**：[例如：`task_queue_v1`]
* **死信佇列 (Dead Letter Queue, DLQ)**：[例如：`dlq_task_queue_v1`，存放無法處理的訊息]

### 2.3 外部 API 契約 (External API Contract) *(若適用)*
```yaml
# OpenAPI 3.0 範例片段
paths:
  /api/v1/[resource]:
    post:
      summary: [描述此 API 的目的]
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                field_name:
                  type: string
                  example: "example_value"
              required:
                - field_name
      responses:
        '200':
          description: 成功
```

---

## 3. 任務狀態機與異常流轉 (Task State Machine)
描述單一任務從拉取到完成（或失敗）的生命週期狀態轉移。
```mermaid
stateDiagram-v2
    [*] --> PENDING : 任務進入 Queue
    PENDING --> RUNNING : Worker 拉取任務
    RUNNING --> SUCCESS : 處理成功
    RUNNING --> RETRYING : 遇到可恢復異常 (如網路逾時)
    RETRYING --> RUNNING : 退避時間到達
    RETRYING --> FAILED : 達到最大重試次數
    RUNNING --> FAILED : 遇到不可恢復異常 (如 Payload 驗證失敗)
    FAILED --> [*] : 移入 DLQ
    SUCCESS --> [*] : 更新結果 / 發布完成事件
```

---

## 4. 資料庫與數據模型設計 (Data Design) *(Optional)*

### 4.1 資料表變更 (Schema Changes / DDL)
```sql
-- 範例：任務執行日誌表
CREATE TABLE task_execution_logs (
    id         SERIAL PRIMARY KEY,
    job_id     VARCHAR(50) NOT NULL,
    status     VARCHAR(20) NOT NULL,  -- PENDING / RUNNING / SUCCESS / FAILED
    error_msg  TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_job_id ON task_execution_logs(job_id);
CREATE INDEX idx_status  ON task_execution_logs(status);
```

### 4.2 關鍵數據字典 (Data Dictionary)
| 欄位名稱 | 數據類型 | 說明 | 允許空值 | 預設值 |
| :--- | :--- | :--- | :--- | :--- |
| `status` | VARCHAR(20) | 任務狀態，限定值見狀態機 | No | 'PENDING' |
| `error_msg` | TEXT | 失敗時的錯誤訊息 | Yes | NULL |

---

## 5. 橫切關注點 (Cross-Cutting Concerns)

### 5.1 可觀測性 (Observability)
* **結構化日誌**：強制輸出 JSON 格式，每筆日誌必須攜帶 `job_id` (Correlation ID)。
  ```json
  {"timestamp": "...", "level": "INFO", "job_id": "job-abc-123", "message": "Task started", "module": "worker"}
  ```
* **健康檢查探針**：
  * **Liveness**：進程運作正常，事件循環無死鎖。
  * **Readiness**：與 Redis/資料庫等核心下游依賴的連線正常。
* **效能指標 (Prometheus Metrics)**：
  * `service_tasks_processed_total` (Counter) — 累計處理任務數（標記 `status`）
  * `service_task_duration_seconds` (Histogram) — 任務耗時分佈
  * `service_active_tasks` (Gauge) — 當前正在執行的任務數

### 5.2 安全性與權限 (Security)
* **日誌脫敏**：確保日誌中不會打印出 Token、密碼或敏感 Payload 欄位。
* **最小權限原則**：服務使用的資料庫帳號，應僅具備其所需表的讀寫權限。

### 5.3 向下相容性與平滑發布 (Backward Compatibility)
* 發布包含新 `JobPayload` 結構的版本時，新代碼必須能正確反序列化並處理尚在佇列中的舊版格式任務。

---

## 6. 技術方案權衡與決策記錄 (Architecture Decisions - MADR)

> [!TIP]
> 詳實記錄面對此技術挑戰時評估過的方案與最終抉擇理由，這是未來維護與重構的關鍵依據。

* **面臨的設計挑戰**：[例如：如何在不遺漏任務的情況下處理 K8s 的頻繁 Pod 驅逐？]
* **已評估的備選方案**：
  * **方案 A**：使用 Celery 任務佇列框架
    * *優點*：生態成熟，功能齊全。
    * *缺點*：對極高吞吐量的輕量任務過於笨重，引入過多不必要依賴。
  * **方案 B**：手動實作 Asyncio Loop + Redis Stream ACK 機制
    * *優點*：極致輕量，完全控制重試與背壓邏輯，ACK 機制確保任務不遺失。
    * *缺點*：需要自行維護更多底層代碼。
* **最終決策與原因**：
  * **決定採用方案 B**。因本服務處理極高吞吐量的輕量任務，Redis Stream 的 ACK 機制能完美達成不遺漏任務的需求，且可避免引入 Celery 帶來的額外運維複雜度。
