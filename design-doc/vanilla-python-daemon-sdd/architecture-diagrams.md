# 系統架構圖集 (Architecture Diagrams)
# 服務名稱：Vanilla Python Long-Lived Daemon

---

## 1. UML 物件關係圖 (Class Diagram)

以下類別圖涵蓋服務進程內所有物件的類型、職責與彼此關係，依循六角架構的依賴方向分層呈現。

```mermaid
classDiagram
    direction TB

    %% ═══════════════════════════════════════════════
    %% LAYER 0 — Config
    %% ═══════════════════════════════════════════════
    class Settings {
        <<pydantic BaseSettings>>
        +queue_concurrency: int
        +graceful_timeout_seconds: int
        +max_retry_attempts: int
        +retry_base_delay_seconds: float
        +health_file_path: str
    }

    %% ═══════════════════════════════════════════════
    %% LAYER 1 — Domain (Pure Python, zero I/O imports)
    %% ═══════════════════════════════════════════════
    class JobStatus {
        <<StrEnum>>
        PENDING
        RUNNING
        RETRYING
        SUCCESS
        FAILED
    }

    class JobPayload {
        <<pydantic BaseModel>>
        +job_id: str
        +task_type: Literal[...]
        +payload: dict[str, Any]
        +created_at: datetime
        +attempt: int
    }

    class QueuePort {
        <<ABC Port>>
        +get() Awaitable~JobPayload~
        +put(job: JobPayload) Awaitable~None~
        +put_dlq(job: JobPayload) Awaitable~None~
    }

    class HealthWriterPort {
        <<ABC Port>>
        +touch() None
    }

    JobPayload --> JobStatus : "has status (runtime)"

    %% ═══════════════════════════════════════════════
    %% LAYER 2 — Application
    %% ═══════════════════════════════════════════════
    class BaseHandler {
        <<ABC>>
        +task_type: ClassVar~str~
        +handle(job: JobPayload) Awaitable~None~
    }

    class HandlerRegistry {
        -_registry: dict~str, type[BaseHandler]~
        +register(handler_cls: type[BaseHandler]) None
        +resolve(task_type: str) BaseHandler
    }

    class WorkerRunner {
        -_container: AppContainer
        -_registry: HandlerRegistry
        -_is_running: bool
        -_semaphore: asyncio.Semaphore
        +run() Awaitable~None~
        +shutdown() Awaitable~None~
        -_process_one(job: JobPayload) Awaitable~None~
        -_handle_with_retry(job, handler) Awaitable~None~
    }

    class AppContainer {
        +settings: Settings
        +queue: QueuePort
        +health_writer: HealthWriterPort
        +initialize() Awaitable~None~
        +close() Awaitable~None~
    }

    WorkerRunner --> AppContainer : "injected via __init__"
    WorkerRunner --> HandlerRegistry : "routes task_type"
    WorkerRunner ..> JobPayload : "consumes"
    HandlerRegistry --> BaseHandler : "manages 0..*"
    AppContainer --> Settings : "owns"
    AppContainer --> QueuePort : "owns via Adapter"
    AppContainer --> HealthWriterPort : "owns via Adapter"

    %% ═══════════════════════════════════════════════
    %% LAYER 3 — Infrastructure (Adapters)
    %% ═══════════════════════════════════════════════
    class MemoryQueueAdapter {
        -_queue: asyncio.Queue
        -_dlq: asyncio.Queue
        +get() Awaitable~JobPayload~
        +put(job) Awaitable~None~
        +put_dlq(job) Awaitable~None~
    }

    class RedisQueueAdapter {
        <<Optional Adapter>>
        -_client: redis.asyncio.Redis
        -_stream_key: str
        -_dlq_key: str
        +get() Awaitable~JobPayload~
        +put(job) Awaitable~None~
        +put_dlq(job) Awaitable~None~
    }

    class DiskHealthWriter {
        -_file_path: pathlib.Path
        +touch() None
    }

    class ConcreteHandler {
        <<Example ProcessDataHandler>>
        +task_type: ClassVar = "process_data"
        +handle(job: JobPayload) Awaitable~None~
    }

    MemoryQueueAdapter ..|> QueuePort : "implements"
    RedisQueueAdapter ..|> QueuePort : "implements optional"
    DiskHealthWriter ..|> HealthWriterPort : "implements"
    ConcreteHandler --|> BaseHandler : "extends"

    %% ═══════════════════════════════════════════════
    %% LAYER 4 — Entrypoint and Signal
    %% ═══════════════════════════════════════════════
    class SignalHandler {
        +register(loop: asyncio.AbstractEventLoop, shutdown_event: asyncio.Event) None
    }

    class Entrypoint {
        <<main.py>>
        +main() Awaitable~None~
    }

    Entrypoint ..> Settings : "reads"
    Entrypoint ..> AppContainer : "bootstraps"
    Entrypoint ..> WorkerRunner : "runs"
    Entrypoint ..> SignalHandler : "registers"
    SignalHandler ..> WorkerRunner : "calls shutdown()"
```

---

## 2. C4 — 系統情境圖 (System Context Diagram, Level 1)

展示 Daemon 服務在整個組織/系統層級中與外部角色、外部系統的邊界與交互關係。

```mermaid
C4Context
    title System Context - Vanilla Python Long-Lived Daemon

    Person(operator, "DevOps / SRE", "部署服務、調整環境變數配置、監控 Pod 健康狀態")
    Person(producer, "任務投遞方", "將結構化任務投入佇列的外部服務或排程器")

    System(daemon, "Vanilla Python Daemon", "長時間運行的背景常駐服務。持續從任務佇列拉取任務、執行業務邏輯，並透過磁碟檔案表達 Liveness 狀態。不暴露任何 HTTP Port。")

    System_Ext(queue_mem, "asyncio.Queue 預設", "進程內記憶體佇列。零外部依賴，適用於單機部署。")
    System_Ext(queue_redis, "Redis Streams 可選", "持久化外部佇列。支援 ACK 機制，任務跨重啟不遺失。透過 QueuePort 抽象替換，不影響業務邏輯。")
    System_Ext(storage, "外部儲存層", "如 PostgreSQL asyncpg 或任何資料庫。透過 StoragePort 抽象接入，未在本骨架中強制要求。")
    System_Ext(k8s, "K8s Container Orchestrator", "管理 Pod 生命週期。透過 Exec Probe 執行 check_health.sh 校驗磁碟健康標記的 mtime。")
    System_Ext(log_agg, "日誌聚合系統", "如 Grafana Loki 或 ELK Stack。從容器 stdout 收集 JSON 格式的結構化日誌，提供可觀測性，無需 HTTP Metrics 端點。")

    Rel(producer, daemon, "投遞任務 JobPayload", "asyncio.Queue.put 或 Redis XADD")
    Rel(operator, daemon, "透過 K8s 管理", "kubectl / Helm")
    Rel(daemon, queue_mem, "預設：拉取任務", "asyncio.Queue.get")
    Rel(daemon, queue_redis, "可選：拉取任務", "XREADGROUP / XACK")
    Rel(daemon, storage, "選用：寫入業務結果", "asyncpg 或其他驅動")
    Rel(daemon, k8s, "更新磁碟健康標記 mtime", "pathlib.Path.touch")
    Rel(k8s, daemon, "Liveness Probe 失敗時重啟 Pod", "SIGKILL 觸發新 Pod")
    Rel(daemon, log_agg, "輸出結構化 JSON 日誌", "stdout 容器日誌管道")

    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")
```

---

## 3. C4 — 容器圖 (Container Diagram, Level 2)

展示服務進程內部的主要「容器」（即主要模組/物件），以及它們之間的協作方式。

```mermaid
C4Container
    title Container Diagram - Vanilla Python Daemon 進程內部視角

    Person_Ext(os_signal, "作業系統 K8s/Docker", "發送 SIGTERM / SIGINT 信號")

    System_Boundary(daemon_process, "Python Daemon 進程") {

        Container(main, "main.py", "Python Entrypoint", "進程啟動點。初始化 Settings、AppContainer，註冊 Signal Handler，啟動 asyncio.run(runner.run())。")

        Container(signal_handler, "SignalHandler", "infrastructure/signal_handler.py", "監聽 SIGTERM / SIGINT。收到信號後設置 shutdown_event，觸發 WorkerRunner 的優雅停機流程。")

        Container(container, "AppContainer", "application/container.py", "依賴注入容器。管理 Settings、QueuePort 實作、HealthWriterPort 實作的生命週期。負責 initialize() 與 close()。")

        Container(runner, "WorkerRunner", "application/runner.py", "核心事件循環。使用 Semaphore 控制併發上限。含 try/except Exception 異常屏障。執行指數退避重試與 DLQ 路由。")

        Container(registry, "HandlerRegistry", "application/handlers/registry.py", "task_type 到 Handler 的路由表。將 JobPayload 分發至正確的業務 Handler。")

        Container(handler, "ConcreteHandler", "application/handlers/*.py", "具體業務邏輯的實作。繼承 BaseHandler，實作 handle(job: JobPayload) 方法。")

        Container(mem_queue, "MemoryQueueAdapter", "infrastructure/adapters/memory_queue.py", "QueuePort 的預設實作。封裝 asyncio.Queue 與 DLQ 邏輯。零外部依賴。")

        Container(health_writer, "DiskHealthWriter", "infrastructure/adapters/health_writer.py", "HealthWriterPort 的實作。每次 Loop 完成後呼叫 Path.touch() 更新健康標記檔案的 mtime。")
    }

    System_Ext(health_file, "/tmp/service_healthy", "磁碟健康標記檔案。由 K8s Exec Probe 讀取 mtime。")
    System_Ext(queue_ext, "asyncio.Queue 或 Redis", "任務佇列。")

    Rel(os_signal, signal_handler, "SIGTERM / SIGINT", "OS Signal")
    Rel(main, signal_handler, "register(loop, event)", "Python call")
    Rel(main, container, "initialize / close", "Python async call")
    Rel(main, runner, "run()", "asyncio.run")
    Rel(signal_handler, runner, "shutdown()", "設置 _is_running = False")
    Rel(runner, container, "獲取 queue, health_writer", "Dependency Injection")
    Rel(runner, registry, "resolve(task_type)", "Python call")
    Rel(registry, handler, "dispatch(job)", "Python async call")
    Rel(container, mem_queue, "owns", "Composition")
    Rel(container, health_writer, "owns", "Composition")
    Rel(mem_queue, queue_ext, "封裝", "asyncio / redis-py")
    Rel(health_writer, health_file, "touch() 更新 mtime", "pathlib / OS syscall")

    UpdateLayoutConfig($c4ShapeInRow="4", $c4BoundaryInRow="1")
```

---

## 4. 架構層次依賴方向圖 (Dependency Rule Visualization)

確認六角架構的依賴方向合規性：**依賴箭頭只能從外層指向內層**，Domain 層不得有任何向外依賴。

```mermaid
graph LR
    subgraph "Layer 4 — Entrypoint"
        E["main.py\nSignalHandler"]
    end

    subgraph "Layer 3 — Infrastructure Adapters"
        I1["MemoryQueueAdapter"]
        I2["RedisQueueAdapter\n(optional)"]
        I3["DiskHealthWriter"]
    end

    subgraph "Layer 2 — Application"
        A1["WorkerRunner"]
        A2["AppContainer"]
        A3["HandlerRegistry\nBaseHandler"]
    end

    subgraph "Layer 0 — Config"
        S["Settings\npydantic-settings"]
    end

    subgraph "Layer 1 — Domain Pure"
        D1["JobPayload\nJobStatus"]
        D2["QueuePort\nHealthWriterPort\nABC Interfaces"]
    end

    E --> A2
    E --> A1
    A2 --> S
    A2 --> D2
    A2 --> I1
    A2 --> I3
    A1 --> A2
    A1 --> A3
    A1 --> D1
    A3 --> D1
    I1 --> D2
    I2 --> D2
    I3 --> D2

    style D1 fill:#1a1a2e,color:#eee,stroke:#4a90d9
    style D2 fill:#1a1a2e,color:#eee,stroke:#4a90d9
    style A1 fill:#16213e,color:#eee,stroke:#7b68ee
    style A2 fill:#16213e,color:#eee,stroke:#7b68ee
    style A3 fill:#16213e,color:#eee,stroke:#7b68ee
    style I1 fill:#0f3460,color:#eee,stroke:#5ba3ff
    style I2 fill:#0f3460,color:#eee,stroke:#5ba3ff
    style I3 fill:#0f3460,color:#eee,stroke:#5ba3ff
    style S fill:#533483,color:#eee,stroke:#c084fc
    style E fill:#1b1b2f,color:#eee,stroke:#f97316
```

> **合規確認**：Domain 層（Layer 1）沒有任何向外的依賴箭頭，保持絕對純潔。Infrastructure 層（Layer 3）的箭頭僅指向 Domain Port 抽象（`QueuePort`、`HealthWriterPort`），而非 Application 層的具體邏輯，符合依賴反轉原則（DIP）。
