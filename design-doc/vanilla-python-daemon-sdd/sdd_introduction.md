# 上手指南 (SDD Onboarding Guide)
# 服務：Vanilla Python Long-Lived Daemon

---

## 一、這個專案在做什麼？

本服務是一個 **Python 底層常駐進程 (Long-Lived Daemon)**，設計目標很精準：

- 持續從任務佇列拉取任務、執行業務邏輯
- **不開啟任何 HTTP Port**（沒有 REST API、沒有 WebSocket、沒有 Prometheus HTTP 端點）
- 對 K8s/Docker 友善：能優雅響應 `SIGTERM` 並安全退出
- 依賴最小化：預設只需要 `pydantic-settings`，其他皆為可選

如果你習慣開發 FastAPI 或 Django 服務，這個專案會讓你意識到「**Python 不開 HTTP 也能很強大**」。

---

## 二、為什麼要用 SDD（規格驅動開發）？

### 傳統開發流程的問題

```
PM 說需求 → 工程師憑記憶開發 → AI 幫你寫了一堆你看不懂的代碼
→ 三個月後沒人知道這段邏輯為什麼這樣寫
```

### SDD 的解法

> **把 AI 當成一個極度聰明但完全沒有默契的實習生。**
> 你不能跟他說「你懂的那種方式做」——你必須把每一個邊界、每一個異常情況都白紙黑字寫清楚。

SDD 強迫你在動手之前先回答三個問題：

| 問題 | 對應文件 |
| :--- | :--- |
| **系統要做什麼？**（行為規格） | `requirements.md` |
| **系統要怎麼做？**（技術設計） | `design.md` |
| **現在要做哪一步？**（任務拆解） | `tasks.md` |

當這三份文件清晰到「任何人（包含 AI）都能讀懂並照著做」時，你就擁有了一個可以被精確執行的「導航地圖」。

---

## 三、文件地圖（先讀這裡！）

本專案的 SDD 文件全部位於當前目錄（`vanilla-python-daemon-sdd/`）。以下是你在開發過程中會接觸到的每份文件，以及它的職責：

```
vanilla-python-daemon-sdd/
│
├── 📖 sdd_introduction.md          ← 你正在讀的這份（先讀這裡）
│
├── 🔴 .speckit.constitution         ← 憲法：列出「絕對不能違背」的紅線
│                                      （不限於你，AI 也必須遵守）
│
├── 📋 requirements.md              ← 功能規格書：系統要做什麼（What）
│                                      用 Gherkin (Given-When-Then) 描述每個行為場景
│                                      包含 Happy Path 和所有異常情境
│
├── 📐 design.md                    ← 技術設計書：系統怎麼做（How）【核心 SDD】
│                                      架構圖、Port 介面、Payload 契約、ADR 決策記錄
│                                      這是 AI Agent 生成代碼的「唯一真理源」
│
├── ✅ tasks.md                     ← 任務拆解清單：現在做哪一步（Steps）
│                                      每個任務有精確的「允許修改範圍」與 DoD 驗收命令
│
├── 🏗️ architecture-diagrams.md    ← 視覺化附件：UML + C4 架構圖
│                                      新人快速建立心智模型的最佳起點
│
└── 🤖 CLAUDE.md / .cursorrules    ← AI Agent 行為規則
                                      告訴 Claude Code / Cursor 怎麼工作
```

### 🎯 新進工程師的閱讀順序

```
architecture-diagrams.md（10 min 建立視覺概念）
         ↓
.speckit.constitution（5 min 了解紅線，記住不能碰什麼）
         ↓
requirements.md（10 min 了解系統行為規約）
         ↓
design.md（重點閱讀！了解介面契約與架構決策）
         ↓
tasks.md（找到目前的任務，開始工作）
```

---

## 四、開發環境設置（5 分鐘）

### 前置需求

- **Python 3.12+**（由 `.python-version` 釘選）
- **uv**（套件管理，取代 pip/poetry）

### 安裝 uv

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# 或透過 Homebrew
brew install uv
```

### 克隆專案並安裝依賴

```bash
# 進入專案目錄（vanilla-python-daemon-sdd 就是整個可執行的 Python 專案）
cd vanilla-python-daemon-sdd/

# 安裝所有依賴（包含 dev 依賴）
uv sync --all-groups

# 驗證環境
uv run python --version      # 應輸出 Python 3.12.x
uv run ruff --version        # 應輸出 ruff x.x.x
uv run pytest --version      # 應輸出 pytest x.x.x
```

### 驗證現有測試全部通過

```bash
uv run pytest tests/ -v --tb=short
```

> [!IMPORTANT]
> 如果這個命令失敗，在開始任何開發工作前必須先修復它。

---

## 五、你必須理解的核心架構（六角架構）

本專案採用 **Hexagonal Architecture（六角架構 / Ports and Adapters）**，這是理解代碼結構最重要的概念。

### 用一句話解釋

> **業務邏輯（Domain）不依賴任何 I/O 庫；I/O 庫依賴業務邏輯定義的介面（Port）。**

### 依賴方向（記住這個！）

```
                    ┌─────────────────────────────────┐
                    │  Entrypoint (main.py)            │
                    │  薄膠水層，只負責組裝            │
                    └────────────────┬────────────────┘
                                     │ 依賴
                    ┌────────────────▼────────────────┐
                    │  Application Layer               │
                    │  (container, runner, handlers)   │
                    │  流程協調，不直接碰 I/O          │
                    └────────┬────────────────┬────────┘
                             │ 依賴           │ 依賴
              ┌──────────────▼──┐      ┌──────▼──────────────┐
              │ Domain Layer    │      │ Domain Layer         │
              │ (models, ports) │◄─────│ 由 Infrastructure   │
              │ ⚠️ 零 I/O 依賴  │ 實作 │ 實作 Port 介面       │
              └─────────────────┘      └─────────────────────┘
```

### 實際案例

想新增一個「用 Oracle 資料庫儲存任務結果」的功能：

| ❌ 錯誤做法 | ✅ 正確做法 |
| :--- | :--- |
| 在 `runner.py` 裡直接 `import oracledb` | 在 `domain/ports.py` 定義 `StoragePort` ABC |
| Application 層直接呼叫 DB | 在 `infrastructure/adapters/` 建立 `OracleStorageAdapter(StoragePort)` |
| 業務邏輯綁死在 Oracle 實作上 | 透過 `AppContainer` 注入 Adapter，Domain 層完全不知道 Oracle 的存在 |

---

## 六、SDD 開發工作流程（每次開工前必看）

> **核心口訣：「未澄清、不動工」**

### Step 1：確認 Open Questions 已歸零

打開 `requirements.md`，找到 **Section 4 — 遺留與開放性問題**。

確認所有問題都已標記為 `[x]`：

```markdown
- [x] Q1: 任務佇列採用 asyncio.Queue 還是 Redis Streams？ ← 已解決
- [ ] Q3: 是否支援多 Handler？  ← ❌ 尚未解決，不能開工！
```

如果還有 `[ ]` 的問題，**必須先找負責人討論並更新文件，才能開始編寫程式碼**。

### Step 2：找到當前任務

打開 `tasks.md`，找到第一個標記為 `[ ]` 的任務，例如：

```markdown
- [ ] Task-02：配置模型 (Settings) 與 Fail-Fast 啟動驗證
    * 關聯規格：REQ-001
    * 代碼修改範圍：
      - src/config/settings.py
      - tests/unit/test_settings.py
    * DoD 命令：uv run pytest tests/unit/test_settings.py -v
```

### Step 3：只修改「允許修改範圍」內的文件

任務中列出的 `代碼修改範圍` 是**硬性邊界**。

如果你發現需要修改範圍外的文件，**先停下來，在群組或 PR 中說明原因，等待批准**。

### Step 4：撰寫測試 → 撰寫實作（TDD 風格）

```bash
# 先讓測試失敗（確認測試邏輯正確）
uv run pytest tests/unit/test_settings.py -v  # 預期：FAILED

# 撰寫實作
# ...

# 讓測試通過
uv run pytest tests/unit/test_settings.py -v  # 預期：PASSED

# 確認沒有 Lint 錯誤
uv run ruff check src/config/ tests/unit/test_settings.py
```

### Step 5：執行 DoD 命令，確認完成

任務的 `完成證明 (Proof of Completion - DoD)` 區塊列出了**必須通過的命令**。

```bash
# 範例 Task-02 的 DoD
uv run ruff check src/config/ tests/unit/test_settings.py
uv run pytest tests/unit/test_settings.py -v --tb=short
```

兩個命令都通過後，才能將 `tasks.md` 中的 `[ ]` 改為 `[x]`。

---

## 七、使用 AI Agent（Claude Code / Cursor）開發

本專案針對 AI 輔助開發做了深度優化。以下是讓 AI 發揮最大效用的方式。

### 啟動 Claude Code

```bash
# 在 vanilla-python-daemon-sdd/ 目錄下啟動
claude
```

Claude Code 會自動讀取 `CLAUDE.md`，了解本專案的架構紅線與工作流程。

### 標準的 AI 指令模板

複製以下指令範本，調整 `[Task ID]` 和 `[具體任務描述]` 後直接對 Claude Code 說：

```
請先完整閱讀以下文件：
1. requirements.md
2. design.md
3. tasks.md

確認 requirements.md Section 4 的所有 Open Questions 已歸零後，
請執行 tasks.md 中的 [Task-02]：配置模型與 Fail-Fast 啟動驗證。

限制：
- 只能修改 tasks.md 中 Task-02 列出的「代碼修改範圍」內的文件。
- 實作完成後，執行 Task-02 的 DoD 命令並將完整輸出回報給我。
- 測試全部通過後，將 tasks.md 的 Task-02 標記為 [x]。
```

### AI 的邊界規則（摘要）

| 規則 | 說明 |
| :--- | :--- |
| No HTTP | AI 不得引入任何 Web 框架或 HTTP Server |
| No ORM | 資料庫只用原生非同步驅動 |
| Port First | 先定義 Port ABC，再實作 Adapter |
| SDD Wins | 代碼與 SDD 衝突時，SDD 文件優先 |
| Scope Lock | 只能修改當前任務的允許範圍 |

---

## 八、程式碼規範速查

### 現代 Python Typing（必須遵守）

```python
# ❌ 禁止（舊式 typing）
from typing import List, Dict, Optional, Union

def process(items: List[str], config: Optional[Dict]) -> Union[int, None]:
    ...

# ✅ 正確（Python 3.10+ 現代寫法）
def process(items: list[str], config: dict[str, int] | None) -> int | None:
    ...
```

### Docstring 格式（Sphinx/reST）

```python
def calculate_backoff(attempt: int, base_delay: float) -> float:
    """
    Compute exponential backoff delay for the given retry attempt.

    Uses the formula: delay = 2^attempt × base_delay

    :param attempt: Zero-indexed retry attempt number.
    :param base_delay: Base delay in seconds from Settings.
    :return: Computed wait time in seconds before the next retry.
    :raises ValueError: If attempt is negative.
    """
    if attempt < 0:
        raise ValueError(f"attempt must be non-negative, got {attempt}")
    return (2 ** attempt) * base_delay
```

### 新增一個 Handler（最常見的開發任務）

```python
# src/application/handlers/process_data.py
from src.application.handlers.base import BaseHandler
from src.domain.models import JobPayload


class ProcessDataHandler(BaseHandler):
    """
    Handle 'process_data' task type by transforming the input payload.

    Registered with the HandlerRegistry in main.py at service startup.
    """

    task_type: str = "process_data"

    async def handle(self, job: JobPayload) -> None:
        """
        Execute data processing logic for the given task.

        :param job: The task payload containing data to process.
        :raises ValueError: If required payload fields are missing.
        :raises ConnectionError: If the downstream service is unreachable (recoverable).
        """
        # 1. Validate your specific payload structure
        if "data_key" not in job.payload:
            raise ValueError(f"Missing required field 'data_key' in job {job.job_id}")

        # 2. Business logic here
        data = job.payload["data_key"]
        # ... process data ...

        # 3. Return normally on success — WorkerRunner handles the rest
```

然後在 `main.py` 的 `_build_registry()` 中註冊：

```python
from src.application.handlers.process_data import ProcessDataHandler

def _build_registry() -> HandlerRegistry:
    registry = HandlerRegistry()
    registry.register(ProcessDataHandler())  # ← 加上這行
    return registry
```

---

## 九、常見問題 FAQ

**Q1：為什麼不能直接在 `runner.py` 裡加資料庫連線邏輯？**

因為那樣會打破六角架構的依賴方向規則。`runner.py` 屬於 Application 層，不能依賴任何具體的 I/O 庫。正確做法是：在 `domain/ports.py` 定義一個 `StoragePort` 抽象介面，在 `infrastructure/adapters/` 建立具體 Adapter，然後透過 `AppContainer` 注入。

**Q2：測試應該 Mock 什麼？**

Application 層的測試只需要 Mock Port 介面（`QueuePort`、`HealthWriterPort`），不需要啟動真實的 Redis 或資料庫。`conftest.py` 已提供現成的 `mock_queue` 和 `mock_health_writer` fixtures。

**Q3：任務失敗要怎麼除錯？**

所有日誌以 JSON 格式輸出到 stdout，每條日誌都帶有 `job_id` 作為 Correlation ID。在 K8s 上可以這樣搜尋：

```bash
kubectl logs <pod-name> | grep '"job_id": "job-001"'
```

**Q4：`requirements.md` 有 Open Question 沒解決，但我老闆叫我先寫代碼怎麼辦？**

先跟老闆溝通為什麼 Open Question 很重要。若真的被強制要求，在 PR 的 description 中明確記錄「這段代碼是在 Q3 未解決的前提下實作的假設版本」，並在 `tasks.md` 中標記 `[ ]` 而非 `[x]`。

---

## 十、變更 SDD 文件的標準程序

> [!CAUTION]
> 修改 SDD 文件的衝擊比修改代碼更大，因為 SDD 是代碼的真理源。

| 情境 | 正確做法 |
| :--- | :--- |
| 發現 `requirements.md` 描述的行為有誤 | 建立 PR，說明錯誤原因，更新文件，由 Tech Lead Review 後合入 |
| 想新增一個 `task_type` | 先更新 `design.md` 的 Interface Contract，等 Review 通過後，再同步更新代碼 |
| 想引入一個新的外部依賴 | 先在 `.speckit.constitution` 的允許依賴清單新增，說明原因，等批准後才能在代碼中使用 |
| 想修改 Port 介面的方法簽章 | 先更新 `design.md` Section 2，因為這是 Breaking Change，所有 Adapter 都需要同步修改 |

---

## 十一、快速指令備忘錄

```bash
# 安裝依賴
uv sync --all-groups

# 執行所有測試
uv run pytest tests/ -v --tb=short --cov=src --cov-report=term-missing

# 只執行 Domain 單元測試（最快）
uv run pytest tests/test_domain/ -v

# Lint 檢查
uv run ruff check src/ tests/

# 自動修復可修復的 Lint 問題
uv run ruff check src/ tests/ --fix

# 格式化代碼
uv run ruff format src/ tests/

# 本地執行 Daemon（測試環境）
HEALTH_FILE_PATH=/tmp/test_healthy uv run python -m src.main

# 測試優雅停機（在另一個 Terminal）
kill -SIGTERM $(pgrep -f "src.main")
```

---

> [!TIP]
> **建議的第一天任務**：在完整閱讀本文件後，執行 `uv run pytest tests/ -v` 確認環境正常，然後打開 `tasks.md` 找到第一個 `[ ]` 任務，開始你的第一個 PR。歡迎加入！🎉
