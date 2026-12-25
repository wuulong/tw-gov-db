# 跨部會知識圖譜補強規格 (SPEC_cross_ministry_graph)

- **建立日期**：2026-12-08
- **定位**：作為現有「樹狀組織架構」與「扁平資料集」之外的第三層補強結構，專注表達樹狀架構無法呈現的**非樹狀跨部會關聯**。

---

## 1. 核心圖譜結構（SQLite 輕量實作）
於 `data/local_gov_org.db` 建立 `kg_nodes` 與 `kg_edges`（符合 DGS v2.0 含 `attribute_json`）：
- **`kg_nodes`**：`(node_id PK, node_type ['TOPIC' | 'ORG' | 'PROCESS'], label, attribute_json)`
- **`kg_edges`**：`(edge_id PK, src_id, rel_type ['CO_REGULATES' | 'TRIGGERS'], dst_id, evidence, attribute_json)`

---

## 2. 兩大非樹狀核心關係
1. **跨部會共管網 (`CO_REGULATES` / `CO_REGULATES_UNIT`)**：
   - 以跨域議題（`TOPIC`，如能源、化學、金融、食品、運輸）為中心節點，同時連向部會（`GOV-AXX`）與具體 Level 2 子單位（`ORG_L2`）。
   - **實踐方式**：從 `ministry_mandate_profiles` 的 `jurisdiction_industries` 自動做跨部會關鍵詞交集，凡 $\ge 2$ 個部會重疊即自動長出 `CO_REGULATES` 與 `CO_REGULATES_UNIT` 邊。
2. **跨部會業務因果/流程鏈 (`TRIGGERS`)**：
   - 表達跨部會監管與生命週期的先後因果（例：`內政部(土地變更)` ➔ `環境部(環評)` ➔ `經濟部(工廠登記)` ➔ `環境部(排放監測)` ➔ `金管會(綠色授信)`）。
   - **雙軌實踐方式（法源萃取 + 場景補強）**：
     1. **法源條文萃取（主力）**：使用 `MATCH_CROSS_MINISTRY_RULE(text)` UDF 從 `law_db` 篩選 `CO_CONSULT` / `PRIOR_PERMIT` / `TRANSFER` 條文，由 `./pa spooler` 本地 LLM 抽成具 `pcode` 證據的單步 `TRIGGERS` 邊。
     2. **真實業務場景補強（串聯）**：依真實應用場景將多條單步法源邊串成完整生命週期鏈，並補上法條未明寫的實務資料流。

---

## 3. CLI 查詢與圖譜演算法 (`./pa gov kg`)
- **1-Hop 查詢**：`./pa gov kg <關鍵字/部會代號> [-j]`
- **多跳路徑追蹤 (BFS)**：`./pa gov kg path <起點> <終點> [-j]`（例：`./pa gov kg path GOV-A13 GOV-A21`）
