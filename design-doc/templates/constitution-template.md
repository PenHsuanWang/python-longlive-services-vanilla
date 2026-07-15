# 專案憲法與設計紅線 (.speckit.constitution)

> [!WARNING]
> 本文件是本服務的底層核心憲法。
> 任何開發人員與 AI Agent 在生成、重構或修改程式碼時，**絕對不得違背**以下規則。
> **本文件是 Single Source of Truth 的基礎層**：修改任何技術堆疊或架構紅線前，必須先更新本文件，再由 AI 重新生成受影響的程式碼。

---

## 1. 執行環境與依賴管理 (Environment & Dependencies)
* **運行環境**：必須使用 **Python 3.12+**，強制啟用非同步語法（`asyncio`）。
* **套件管理**：本服務強制使用 **uv**。任何時候嚴禁直接呼叫 `pip` 或建立 `poetry` 配置。
* **程式碼品質**：強制使用 **Ruff** 進行靜態檢查、排版與 Linter 約束。提交前必須通過 `ruff check` 與 `ruff format --check`。

---

## 2. 架構風格與設計原則 (Architecture & Principles)
* **六角架構 (Hexagonal Architecture / Ports and Adapters)**：
  * 必須嚴格遵守**依賴反轉原則 (DIP)**：高層模組不應依賴低層模組，兩者都應依賴抽象。
  * **核心領域層 (Domain Layer)** 必須保持絕對純潔，嚴禁導入任何基礎設施庫（例如：`FastAPI`、`redis`、`oracledb`、`SQLAlchemy` 等）。
  * 所有對外部系統的互動，必須通過 Domain 層定義的 **Port (Abstract Interface)** 進行，由 **Adapter 層** 負責具體 I/O 實現。

---

## 3. 類型與編碼風格規範 (Coding Standards)
* **現代 Typing 系統 (Python 3.10+)**：
  * **禁止**使用舊版 `typing` 的 `List`、`Dict`、`Union`、`Optional` 等泛型。
  * **必須**使用內置泛型：`list[str]`、`dict[str, int]`、`tuple[int, ...]`。
  * 聯合類型必須使用 `|` 運算子（例如：`int | str`，`float | None`）。
  * 所有公開函數與方法的引數及回傳值，必須標註完整的類型提示。
* **錯誤處理哲學**：
  * 優先採用 **EAFP** (Easier to Ask for Forgiveness than Permission)，合理使用 `try...except` 處理 I/O 與字典訪問。
  * 函數入口處應設置 **Guard Clauses** (衛句)，若條件不符則立即 return 或 raise，避免深層巢狀縮排。
* **文件字串 (Docstrings)**：所有公開模組、類別與方法必須含有 **Sphinx/reST 格式**的 Docstring，描述「為何 (Why)」與「做什麼 (What)」，禁止手動重複聲明已有類型提示的類型資訊。

---

## 4. 常駐服務進程管理紅線 (Long-Lived Service / Daemon Red Lines)
以下規則專門針對 Python 常駐服務 (Daemon) 的穩定性設計，**不得違背**：
* **優雅停機 (Graceful Shutdown)**：服務必須監聽 `SIGTERM` 與 `SIGINT` 信號，並實作排空機制 (Draining)。收到關閉信號後，必須等待當前進行中的任務完成（或達到超時）才可退出。
* **Fail-Fast 啟動**：服務在初始化時必須驗證所有配置（透過 `pydantic-settings`）。若有任何必要的環境變數缺失，必須**立即報錯退出**，嚴禁在配置不完整的狀態下靜默啟動。
* **異步任務安全**：所有背景 Loop 必須在最外層包含 `try...except Exception` 屏障，捕獲非致命錯誤後配合**指數退避算法 (Exponential Backoff)** 重試，不得讓單一 Task 的崩潰導致整個進程退出。

---

## 5. 模組專屬核心紅線 (Module-Specific Red Lines)
> [!NOTE]
> 此章節由各服務團隊自行填寫，記錄與當前服務業務邏輯高度關聯的硬性限制。

* [此處填寫模組專屬規則，範例如下：]
* **範例：雙軌計數器架構限制**：
  * **Sliding Window Counter** 必須使用 `deque` + `Counter` 維持 $O(1)$ 效能，嚴防內存洩漏。
  * **PM Counter** 必須維持極簡設計（僅支援遞增、重置與計算佔比），不得與時間軸計算法雜揉。
  * 雙軌計數器必須獨立運作，一條生產紀錄必須同時派發給兩者更新，確保隨時切換時數據皆為最新。
