# 系統行為規格書 (System Behavioral Specification) - [專案名稱/功能名稱]

> [!NOTE]
> 本文件定位為 SDD 體系的 **「功能規格書 (Spec / Requirements)」**，聚焦於描述「系統要做什麼 (What)」。
> 依照 **Single Source of Truth** 原則：若業務邏輯有任何變更，必須先修改本文件，再由 AI 重新生成程式碼。

---

## 1. 業務背景與核心價值
* **背景描述**：[簡要說明為什麼要開發此功能，要解決什麼業務痛點或滿足什麼使用者需求。]
* **核心價值/目標**：[明確指出本期開發最核心要達成的指標或價值，如提高吞吐量、減少延遲、提升某轉換率等。]

---

## 2. 影響範圍與非目標 (Goals & Non-Goals)
* **關聯子系統 / 服務**：
  * [服務 A（例如：Worker 常駐服務）]
  * [服務 B（例如：Redis 狀態管理器）]
* **目標 (Goals)**：
  * [目標 1：支援 ...]
  * [目標 2：保障 ...]
* **非目標 (Non-Goals)**：
  * [明確說明本期不做、留待未來或排除在外的邊界，這是防止需求蔓延的安全閥門。]
  * [非目標 1：暫不支援 ...]
  * [非目標 2：不處理 ...]

---

## 3. 可驗證之系統行為規約 (Behavioral Requirements)

> [!NOTE]
> 使用結構化的 Gherkin (Given-When-Then) 語法編寫具體業務場景，確保行為描述具備「運行期可驗證性」。
> **原則四 — 防禦性邊界**：對每個 Requirement，必須包含 Happy Path 以外的異常與臨界情境。

### Requirement: REQ-001_[行為簡述]
系統 SHALL 具備 [某核心能力] 之能力。

#### Scenario: [正常情境 - Happy Path]
* **GIVEN** [前置條件，例如：用戶當前等級為黃金會員且累積積分為 980]
* **WHEN** [觸發事件，例如：用戶成功支付一筆訂單並獲得 30 積分]
* **THEN** [預期系統行為，例如：系統將用戶等級變更為白金會員]
* **AND** [附加系統行為，例如：發送升級通知且記錄審計日誌]

#### Scenario: [異常情境 - Edge Case / Failure]
* **GIVEN** [前置條件]
* **WHEN** [觸發事件（例如：輸入無效的資料格式）]
* **THEN** [預期系統行為（例如：系統記錄 ERROR 日誌，狀態更新為 FAILED，不進行重試）]

#### 前置條件 (Pre-conditions)
> 執行此功能前，系統必須滿足以下狀態：
* [例如：訊息 Payload 必須符合 `JobPayload` Schema 的強型別定義]
* [例如：目標機台的 `machine_id` 必須存在於系統的已知機台清單中]

#### 後置條件 (Post-conditions)
> 執行成功後，系統狀態將發生以下改變：
* [例如：任務執行日誌 `task_execution_logs` 中對應紀錄的狀態更新為 `SUCCESS`]
* [例如：相關計數器的數值已被更新，並可透過 API 查詢到最新統計結果]

#### 異常處理 (Exception Handling)
> 若執行失敗，系統 SHALL：
* [例如：若 Payload 驗證失敗，記錄 `ERROR` 日誌，將任務移入死信佇列（DLQ），不進行重試]
* [例如：若下游資料庫暫時不可達，觸發指數退避重試機制，最多重試 3 次]

---

### Requirement: REQ-002_[另一個行為簡述]
系統 SHALL 具備 [另一核心能力]。

#### Scenario: [正常情境]
* **GIVEN** ...
* **WHEN** ...
* **THEN** ...

#### Scenario: [異常情境]
* **GIVEN** ...
* **WHEN** ...
* **THEN** ...

#### 前置條件 (Pre-conditions)
* [...]

#### 後置條件 (Post-conditions)
* [...]

#### 異常處理 (Exception Handling)
* [...]

---

## 4. 遺留與開放性問題 (Open Questions)

> [!CAUTION]
> **在此區塊所有問題歸零前，開發團隊與 AI Agent 絕對不能動工編寫底層程式碼！**
> 任何含有未解決 Open Questions 的任務，在 Kanban 面板上不允許被拖拽至 "In Progress" 狀態。

* [ ] **Q1**：[問題描述，例如：若外部事件在 5 秒內沒有回應，是否應自動重試？]
  * *負責人*：[姓名 (角色)]
  * *當前狀態*：[討論中 / 已決議：...]
* [ ] **Q2**：[問題描述]
  * *負責人*：[姓名 (角色)]
  * *當前狀態*：[討論中 / 已決議：...]

---

## 5. 驗證標準 (Testability)

> [!TIP]
> **原則五 — 測試雙向綁定**：無法自動驗證的規格就不是好規格。在此列出每項 Requirement 的自動化驗證標準。

| Requirement | 驗證方式 | 測試類型 | 驗收標準 |
| :--- | :--- | :--- | :--- |
| REQ-001 | `pytest tests/unit/test_[feature].py` | 單元測試 | 覆蓋率 ≥ 95%，所有 Scenario 均有對應斷言。 |
| REQ-002 | `pytest tests/integration/test_[feature].py` | 整合測試 | 驗證 Payload 從佇列到資料庫的完整寫入鏈路。 |
