# 規格書：跨部會法規與組織深層圖譜應用 (`T261208-GOV-DEEP01`)

- **Task ID**：`T261208-GOV-DEEP01`
- **建立日期**：2026-12-08
- **實作狀態**：✅ Phase 1 ~ Phase 5 全部完成並驗證（2026-12-08）
- **目標資料庫**：`events-2026Q3/gov-db-in/tw-gov-db/data/local_gov_org.db`
- **前置基座**：`./pa gov who`（主管機關定位）、`./pa gov charter`（階層式處務規範解析）、`kg_nodes` (1,804) / `kg_edges` (939)

---

## 實作階段與設計規格（依序推進）

### Phase 1：組織沿革與舊法管轄權對齊 (`Temporal Org-Law Mapping`)
- **目標**：解決現行法規仍大量出現改制前機關名稱（如農委會、環保署、營建署、工業局、能源局等）導致權責斷裂的問題。
- **資料模型**：
  - 於 `kg_nodes` 新增 `LEGACY_ORG` 節點；於 `kg_edges` 新增 `SUCCEEDS` 邊（`新機關 ➔ SUCCEEDS ➔ 舊機關`，附帶改制年份與依據）。
  - 於 `local_gov_org.db` 建立/更新 `org_lineage_map`（或直接透過 `kg_edges` 查詢）。
- **CLI / API**：
  - `resolve_authority` 與 `charter_resolver` 自動將舊機關名稱映射至現制部會與二級單位。
  - `./pa gov lineage <舊機關名稱>`：查詢改制沿革與現制對應單位。

### Phase 2：權責重疊與「三不管地帶」診斷 (`Jurisdiction Overlap & Gap Audit`)
- **目標**：全庫體檢「法規指定主管機關，但處務規範找不到承辦司署（真空）」與「多司署重複認領同一產業/業務（重疊）」。
- **演算法**：
  - **重疊偵測**：統計 `CO_REGULATES_UNIT` 同一 `TOPIC` 指向多個不同部會/二級單位的熱區。
  - **真空偵測**：比對 `ministry_mandate_profiles` 與 `kg_edges`，標記缺乏二級單位承接或缺乏法規依據的節點。
- **CLI**：`./pa gov audit-jurisdiction [--json]`

### Phase 3：公文會辦與請購簽核自動推薦 (`Co-sign & Routing Recommendation`)
- **目標**：輸入公文主旨、計畫書摘要或採購需求，自動判定「主辦司署 + 應會辦單位清單 + 法條依據」。
- **演算法**：結合 `MATCH_CROSS_MINISTRY_RULE` UDF + `resolve_authority` + `CO_REGULATES_UNIT` 權重排序。
- **CLI**：`./pa gov cosign "<主旨或摘要>" [--json]`

### Phase 4：法規修正的「連鎖衝擊半徑」(`Regulatory Blast Radius`)
- **目標**：從 `law_db` 萃取「準用」、「依……規定」、「會同……定之」等條文引用邊（`REFERENCES` / `AUTHORIZED_BY`）。
- **演算法**：從目標法規出發執行有向圖 BFS，列出受影響的「子法、處務規範、應通知之二級司署」。
- **CLI**：`./pa gov blast "<法規名稱>" [--depth 2] [--json]`

### Phase 5：跨部會申辦「時序路徑組裝」(`Compliance Workflow DAG`)
- **目標**：將法規中的「前置許可／同意函」條件組裝為有向無環圖（DAG），輸出「先找誰 ➔ 拿什麼書件 ➔ 再找誰」的標準申辦時序。
- **CLI**：`./pa gov workflow "<申辦主題>" [--json]`
