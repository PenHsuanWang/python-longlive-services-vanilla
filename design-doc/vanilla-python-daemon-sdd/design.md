# 詳細技術設計說明書 (Detailed Design Specification)
# 服務名稱：Vanilla Python Long-Lived Daemon

> [!NOTE]
> 本文件定位為 SDD 體系的 **「技術實作計畫 (Plan / Design)」**，聚焦於描述「系統要怎麼做 (How)」。
>
> 🤖 **AI Agent 核心原則**：
> 1. **Single Source of Truth**：本文件是技術架構的唯一真理。若技術決策有任何變更，必須先修改本文件，再由 AI 重新生成程式碼。
> 2. **Interface & Contract-First**：必須先精確定義所有 Port（抽象介面）與 Payload Schema，再考慮 Adapter 的具體實作。

---

## 1. 服務架構與多視角設計 (Architectural Views)

### 1.1 上下文視角 (Context Viewpoint)
本服務為一個純粹的進程，無任何對外暴露的 Port（無 HTTP、無 gRPC）。所有交互皆為**主動拉取**或**磁碟寫入**。

```mermaid
graph TD
    subgraph "本服務進程邊界"
        Service[Vanilla Python Daemon]
    end

    Env[環境變數 (.env / K8s ConfigMap)] -->|啟動時注入配置| Service
    Queue[(任務佇列\nasyncio.Queue / Redis Streams)] -->|拉取任務| Service
    Service -->|寫入結果 (選用)| Storage[(儲存層\n如 asyncpg / 任何 Adapter)]
    Service -->|更新 mtime| HealthFile["/tmp/service_healthy\n(磁碟健康標記檔案)"]
    Monitor[K8s Liveness Probe\n外部 Shell 腳本] -->|讀取 mtime 校驗| HealthFile

    style Service fill:#1a1a2e,color:#eee
    style HealthFile fill:#16213e,color:#eee
```

### 1.2 組成視角 (Composition Viewpoint)
服務進程的內部模組結構，嚴格依循六角架構：
```mermaid
classDiagram
    direction TB
    class Settings {
        +queue_concurrency: int
        +graceful_timeout_seconds: int
        +health_file_path: str
        +model_config: SettingsConfigDict
    }
    class AppContainer {
        +settings: Settings
        +queue: QueuePort
        +storage: StoragePort
        +health_writer: HealthWriterPort
        +initialize() Async
        +close() Async
    }
    class WorkerRunner {
        -_container: AppContainer
        -_is_running: bool
        -_semaphore: asyncio.Semaphore
        +run() Async
        +shutdown() Async
        -_process_one(job: JobPayload) Async
        -_handle_recoverable_error(job, exc, attempt) Async
    }
    class SignalHandler {
        +register(loop, shutdown_event) void
    }
    note for AppContainer "依賴注入容器\n持有所有 Port 的實作 (Adapters)"
    note for WorkerRunner "只依賴 AppContainer\n不直接依賴任何基礎設施庫"

    WorkerRunner --> AppContainer : Dependency Injection
    AppContainer --> Settings : Owns
    Entrypoint ..> SignalHandler : Registers
    Entrypoint ..> AppContainer : Bootstraps
    Entrypoint ..> WorkerRunner : Runs
```

#### 服務目錄結構（建議）
```
my_daemon/
├── main.py                     # Entrypoint：配置初始化、信號註冊、啟動循環
├── config/
│   └── settings.py             # pydantic-settings 配置模型
├── domain/
│   ├── models.py               # JobPayload、JobStatus 等純資料模型（無 I/O 依賴）
│   └── ports.py                # Port 抽象介面（QueuePort、StoragePort、HealthWriterPort）
├── application/
│   ├── container.py            # AppContainer：資源生命週期管理與依賴注入
│   ├── runner.py               # WorkerRunner：核心 Loop、Semaphore、異常屏障
│   └── handlers/
│       ├── base.py             # 抽象 Handler 基類
│       └── registry.py         # task_type → Handler 的路由 Registry
├── infrastructure/
│   ├── adapters/
│   │   ├── memory_queue.py     # asyncio.Queue 實作的 QueuePort（預設）
│   │   ├── redis_queue.py      # Redis Streams 實作的 QueuePort（可選）
│   │   └── health_writer.py    # 磁碟 mtime 更新的 HealthWriterPort 實作
│   └── signal_handler.py       # SIGTERM/SIGINT 信號監聽器
└── tests/
    ├── unit/
    │   ├── test_settings.py
    │   ├── test_models.py
    │   ├── test_worker_runner.py
    │   ├── test_handlers.py
    │   └── test_health_writer.py
    └── integration/
        └── test_graceful_shutdown.py
```

### 1.3 邏輯視角：服務生命週期時序圖 (Logical Viewpoint)
```mermaid
sequenceDiagram
    autonumber
    participant OS as 作業系統 (K8s/Docker)
    participant Main as main.py (Entrypoint)
    participant Container as AppContainer
    participant Runner as WorkerRunner
    participant Handler as TaskHandler

    OS->>Main: 啟動進程 (python main.py)
    Main->>Container: Settings 驗證（Fail-Fast）
    alt 配置缺失
        Container-->>Main: ValidationError
        Main-->>OS: Exit Code 1 ❌
    end
    Main->>Container: initialize()：初始化佇列、連線池
    Main->>Main: 註冊 SIGTERM / SIGINT 信號監聽器
    Main->>Runner: run()：啟動非同步事件循環
    loop Worker Loop（is_running == True）
        Runner->>Container: queue.get()：拉取任務
        Runner->>Runner: semaphore.acquire()：檢查併發上限
        Runner->>Handler: handle(job)：執行業務邏輯
        alt 執行成功
            Handler-->>Runner: None（Success）
            Runner->>Container: health_writer.touch()：更新 mtime
        else 可恢復異常（重試 ≤ 3 次）
            Handler-->>Runner: ConnectionError / TimeoutError
            Runner->>Runner: 指數退避等待後重試
        else 不可恢復異常 或 達到重試上限
            Handler-->>Runner: ValidationError / MaxRetryExceeded
            Runner->>Container: queue.put_dlq(job)：移入 DLQ
        end
        Runner->>Runner: semaphore.release()
    end

    OS->>Main: SIGTERM 信號 🛑
    Main->>Runner: shutdown()：is_running = False（停止拉取）
    Runner->>Runner: 等待當前 Tasks 完成（或 GRACEFUL_TIMEOUT_SECONDS）
    Main->>Container: close()：關閉連線池與資源
    Main-->>OS: Exit Code 0 ✅
```

---

## 2. 介面與契約定義 (Interface Contracts)

> [!IMPORTANT]
> **原則二 — 介面與契約驅動**：以下所有 Port 和 Model 必須在任何 Adapter 或 Handler 實作之前完成定義，並作為唯一的技術契約。

### 2.1 核心資料模型 (Core Data Models)
```python
# domain/models.py
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class JobStatus(StrEnum):
    """任務狀態的有限狀態機定義。"""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    RETRYING = "RETRYING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class JobPayload(BaseModel):
    """
    從任務佇列拉取的任務負載結構，作為服務的核心輸入契約。

    :param job_id: 任務唯一識別符，同時作為 Correlation ID 貫穿所有日誌。
    :param task_type: 任務類型，決定路由至哪個 Handler；必須是已知的 Literal 值。
    :param payload: 任務攜帶的具體資料，結構由各 Handler 自行驗證。
    :param created_at: 任務建立的 UTC 時間戳記。
    :param attempt: 當前嘗試次數（第一次為 0），由 WorkerRunner 管理。
    """
    job_id: str = Field(..., min_length=1)
    task_type: Literal["process_data", "send_notification"]  # ← 填入實際業務類型
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    attempt: int = Field(default=0, ge=0)
```

### 2.2 Port 抽象介面 (Port Interfaces)
```python
# domain/ports.py
from __future__ import annotations

from abc import ABC, abstractmethod

from .models import JobPayload


class QueuePort(ABC):
    """
    任務佇列的抽象 Port，隔離 Worker 與具體佇列實作的依賴。
    預設由 asyncio.Queue 的記憶體實作，可替換為 Redis Streams 實作。
    """

    @abstractmethod
    async def get(self) -> JobPayload:
        """
        從佇列拉取下一個待處理的任務，若無任務則等待（阻塞）。

        :return: 下一個待處理的 JobPayload。
        """
        ...

    @abstractmethod
    async def put(self, job: JobPayload) -> None:
        """
        將任務放入佇列（通常用於重試或 DLQ 的投遞）。

        :param job: 待投遞的任務負載。
        """
        ...

    @abstractmethod
    async def put_dlq(self, job: JobPayload) -> None:
        """
        將無法處理的任務移入死信佇列（Dead Letter Queue）。

        :param job: 需要進入 DLQ 的任務負載。
        """
        ...


class HealthWriterPort(ABC):
    """
    健康標記更新的抽象 Port，透過磁碟檔案的 mtime 表達 Liveness 狀態。
    不依賴任何 HTTP Server，對外暴露零 Port。
    """

    @abstractmethod
    def touch(self) -> None:
        """
        更新健康標記的修改時間（mtime），表示服務仍在正常運行。
        此操作應極為輕量，不得阻塞 asyncio 事件循環。
        """
        ...
```

### 2.3 配置模型 (Settings Schema)
```python
# config/settings.py
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    服務的強型別配置模型。所有欄位從環境變數讀取。
    無預設值的欄位為必填項，缺失時啟動即 Fail-Fast（ValidationError）。
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # 並發控制
    queue_concurrency: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Worker 同時處理的最大任務數（asyncio.Semaphore 上限）",
    )

    # 優雅停機
    graceful_timeout_seconds: int = Field(
        default=10,
        ge=1,
        description="收到 SIGTERM 後，等待當前任務完成的最大秒數",
    )

    # 重試控制
    max_retry_attempts: int = Field(
        default=3,
        ge=0,
        description="可恢復異常的最大重試次數，達到上限後移入 DLQ",
    )
    retry_base_delay_seconds: float = Field(
        default=1.0,
        gt=0,
        description="指數退避算法的基準等待時間（秒）",
    )

    # 健康檢查（磁碟檔案方案）
    health_file_path: str = Field(
        default="/tmp/service_healthy",
        description="健康標記檔案路徑，Worker 每個循環成功後更新其 mtime",
    )
```

---

## 3. 任務狀態機與異常流轉 (Task State Machine)

```mermaid
stateDiagram-v2
    [*] --> PENDING : 任務進入佇列 (QueuePort.put)
    PENDING --> RUNNING : WorkerRunner 拉取任務 (QueuePort.get)

    RUNNING --> SUCCESS : Handler 執行成功
    RUNNING --> RETRYING : 拋出可恢復異常\n(ConnectionError, TimeoutError)
    RUNNING --> FAILED : 拋出不可恢復異常\n(ValidationError, ValueError)

    RETRYING --> RUNNING : 退避時間到達\n且 attempt < max_retry_attempts
    RETRYING --> FAILED : attempt >= max_retry_attempts

    FAILED --> [*] : 移入 DLQ (QueuePort.put_dlq)
    SUCCESS --> [*] : 更新 HealthWriter mtime
```

**可恢復異常清單 (Recoverable Exceptions)**：
* `ConnectionError`、`TimeoutError`、`OSError`（I/O 相關）

**不可恢復異常清單 (Unrecoverable Exceptions)**：
* `pydantic.ValidationError`（Payload 格式錯誤）
* `ValueError`、`KeyError`（業務邏輯錯誤）
* `NotImplementedError`（未知 task_type）

---

## 4. 橫切關注點 (Cross-Cutting Concerns)

### 4.1 可觀測性：結構化 JSON 日誌（無 HTTP Metrics）
本服務唯一的可觀測性手段是標準輸出 (stdout) 的 **JSON 格式結構化日誌**。不開啟任何 HTTP 端點。

每行日誌的必填欄位：

```json
{
  "timestamp": "2026-07-15T11:00:00.123Z",
  "level": "INFO",
  "job_id": "job-abc-123",
  "message": "Task started",
  "module": "application.runner",
  "attempt": 0
}
```

| 欄位 | 類型 | 說明 |
| :--- | :--- | :--- |
| `timestamp` | ISO 8601 UTC | 日誌產生時間 |
| `level` | Enum | `DEBUG`、`INFO`、`WARNING`、`ERROR`、`CRITICAL` |
| `job_id` | str / null | Correlation ID；無任務上下文時為 `null` |
| `message` | str | 人類可讀的事件描述 |
| `module` | str | 日誌產生的 Python 模組路徑 |
| `attempt` | int | 當前任務的嘗試次數（重試場景必填） |

**實作方式**：使用 Python 標準庫 `logging` 模組配合自訂 `JSONFormatter`，不引入任何第三方日誌庫。

### 4.2 健康檢查（磁碟 mtime 方案，無 Web 協定）
服務不開啟任何 HTTP Port。Liveness 透過磁碟檔案 mtime 實現：

1. **服務側**：每次 Worker Loop 成功完成後，呼叫 `HealthWriterPort.touch()` 更新 mtime。
2. **監控側**：外部 Shell 腳本或 K8s Exec Probe 執行以下邏輯：
   ```bash
   #!/bin/bash
   # check_health.sh
   HEALTH_FILE="${HEALTH_FILE_PATH:-/tmp/service_healthy}"
   MAX_AGE_SECONDS="${LIVENESS_MAX_AGE:-60}"
   if [ ! -f "$HEALTH_FILE" ]; then exit 1; fi
   FILE_AGE=$(( $(date +%s) - $(date -r "$HEALTH_FILE" +%s) ))
   if [ "$FILE_AGE" -gt "$MAX_AGE_SECONDS" ]; then exit 1; fi
   exit 0
   ```
3. **K8s Liveness Probe 範例**：
   ```yaml
   livenessProbe:
     exec:
       command: ["/bin/sh", "/scripts/check_health.sh"]
     initialDelaySeconds: 30
     periodSeconds: 30
     failureThreshold: 3
   ```

### 4.3 安全性與權限 (Security)
* **日誌脫敏**：`payload` 欄位中任何包含 `password`、`token`、`secret`、`key` 字樣的子鍵，在日誌輸出時必須以 `"***"` 遮罩。
* **最小權限**：服務進程僅需對 `HEALTH_FILE_PATH` 所在目錄具有寫入權限；資料庫帳號僅需目標表的讀寫權限。

### 4.4 向下相容性 (Backward Compatibility)
* 當 `JobPayload` 新增非必填欄位時，舊版訊息（缺少該欄位）必須能透過 Pydantic `default` 值正確反序列化，不得導致 `ValidationError`。
* `task_type` 的 `Literal` 若需要新增類型，**必須保留所有舊有值**，確保仍在佇列中的舊版任務能被正確路由。

---

## 5. 技術方案權衡與決策記錄 (Architecture Decisions - MADR)

### ADR-001：任務佇列選擇 asyncio.Queue（預設）vs Redis Streams

* **面臨的設計挑戰**：服務需要一個任務佇列來解耦任務投遞方與 Worker，選型需在「零外部依賴」與「任務持久化（跨進程重啟不遺失）」之間取捨。
* **已評估的備選方案**：
  * **方案 A**：`asyncio.Queue`（純記憶體）
    * *優點*：零外部依賴，進程重啟延遲極低，測試極易 Mock。
    * *缺點*：進程崩潰時，記憶體中未完成的任務**永久遺失**。
  * **方案 B**：Redis Streams + Consumer Group
    * *優點*：任務持久化，跨重啟不遺失；天然支援 ACK 確認機制，避免任務遺漏。
    * *缺點*：引入 Redis 外部依賴，本地開發需要啟動 Redis 容器。
* **最終決策**：**預設採用方案 A（`asyncio.Queue`）**，透過 `QueuePort` 抽象隔離，使用者可按需替換為方案 B 的 Redis Streams Adapter，**不修改任何 Domain 或 Application 層代碼**。

### ADR-002：健康檢查採用磁碟 mtime 方案 vs HTTP 端點

* **面臨的設計挑戰**：K8s 要求 Pod 提供 Liveness 探針，但服務設計宗旨是「無 Web 協定、最小依賴」。
* **已評估的備選方案**：
  * **方案 A**：HTTP 端點（如 `aiohttp` 或 `FastAPI` 的 `/health` 路由）
    * *優點*：符合 K8s HTTP Liveness Probe 的標準方式。
    * *缺點*：違反「無 Web 框架」的設計憲法；引入額外的 I/O Loop 與安全面。
  * **方案 B**：磁碟 mtime 標記檔案 + K8s Exec Probe
    * *優點*：完全符合「無 HTTP」的設計宗旨，零額外依賴；`pathlib.Path.touch()` 的開銷極低。
    * *缺點*：需要外部 Shell 腳本配合，監控方式不如 HTTP 直觀。
* **最終決策**：**採用方案 B（磁碟 mtime）**，完全符合服務設計憲法，且在 K8s Exec Probe 場景下是成熟的標準做法。

### ADR-003：可觀測性採用結構化 JSON 日誌 vs Prometheus HTTP Metrics

* **面臨的設計挑戰**：服務需要提供足夠的可觀測性，但不允許開啟任何 HTTP Port。
* **已評估的備選方案**：
  * **方案 A**：`prometheus_client` 的 HTTP 模式（`start_http_server()`）
    * *優點*：與 Prometheus 生態原生整合。
    * *缺點*：內部啟動一個 HTTP Server，違反設計憲法。
  * **方案 B**：結構化 JSON 日誌輸出至 stdout，由 Grafana Loki / ELK 等日誌聚合工具消費
    * *優點*：零額外依賴，與容器化部署的標準日誌收集流程完全相容。
    * *缺點*：若需要數值型 Metrics 看板，需要在日誌聚合層額外進行日誌解析與指標提取。
* **最終決策**：**採用方案 B（結構化 JSON 日誌）**，作為唯一可觀測性手段，符合設計憲法。
