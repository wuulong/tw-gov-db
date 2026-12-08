# 中央部會藍圖先行與執掌 Profile 建構規格 (SPEC_ministry_blueprint_pipeline)

- **建立日期**：2026-12-08
- **定位**：`tw-gov-db` 全面性部會藍圖建構規範（一次性全面盤點與結構化建庫，無須獨立為 Skill）。

---

## 1. 核心原則
1. **框架先行、按需注水（Blueprint-First, Need-Driven）**：先在 `tw-gov-db` 產出全臺 35 個行政院二級機關的業務藍圖與執掌 Profile，外部專案有需求時再依藍圖建置對應子模組。
2. **Legacy Frozen**：既有已建置專案（`tw-moea-db`, `tw-moenv-db`, `tw-med-db`, `tw-moi-db`, `tw-agro-db`, `tw-fsc-db`）維持既有代號不變，大改時再對齊。
3. **全域唯一兩碼前綴**：所有新部會模組一律使用 `<2碼部會><2碼數字>`（登錄於 `data/org_tree/module_prefix_registry.json`），確保全域無歧義。
4. **深度止步線（Depth Ceiling）**：中央部會做到 **Level 2（司處 / 三級署局）** 為止（僅具獨立資料集之四級機關按需例外）；地方政府做到 **Level 3（區/鄉鎮市公所與二級機關）** 為止，不展開至科/股或里辦公處。
5. **由上而下建構、由下而上回補（Top-Down Build, Bottom-Up Rollup）**：Level 2 完成後須向上彙整回補 Level 1 的 `agencies` 與 `jurisdiction_industries`。

---

## 2. 四步驟建構管線（零雲端 Token）
1. **確定性熱度分析**：執行 `scripts/analyze_ministry_data_profile.py <部會名稱>`，從 `gov_opendata_platform.db` 取得機關與分類資料集分布。
2. **處務規程對照**：結合 `g10_cli.py` 確認本部業務司處與三級署局法定職掌。
3. **本地 LLM 受控萃取**：透過 `./pa spooler`（`gemma3`/`gemma4`）產出符合 `docs/specs/ministry_profile.schema.json` 的結構化 Profile JSON。
4. **DGS v2.0 落庫與組織樹同步**：將通過驗證的 Profile JSON 存入 SQLite `ministry_mandate_profiles.attribute_json`，並更新 `docs/reports/org_charts/中央政府_部會子模組組織樹.txt`。

---

## 3. 後續演進：Level 2 進來後的回填規範
- **問題背景**：部分部會（如運動部、原民會）在 `data.gov.tw` 的提供機關僅標註部會全銜，導致 Level 1 藍圖的 `suggested_modules[*].agencies` 暫時只填部會名稱。
- **回填動作**：當該部會完成 **Level 2（處務規程展開）** 寫入 `ministry_mandate_profiles (level=2)` 後，須執行一次回填對齊，將具體的內部司處/署局名稱更新至 Level 1 的 `suggested_modules[*].agencies` 與 `中央政府_部會子模組組織樹.txt`。

---

## 4. 暫時孵化區 (`g99_incubator`) 與無痛移轉規範
- **問題背景**：外部專案提出需求時往往需要當場解決，無法等待獨立部會專案建置完成。
- **實體落點**：
  - **程式模組**：`src/modules/g99_incubator/<module_code>_*.py`（例：`tc10_transit.py`）
  - **暫存資料庫**：`data/incubator.db`（所有資料表強制加上 `<module_code>_` 前綴，如 `tc10_train_schedule`）
- **生命週期**：
  1. `OPEN` ➔ `INCUBATING`：於 `g99_incubator/` 實作並透過 `./pa gov need` 追蹤。
  2. `INCUBATING` ➔ `MIGRATED`：該部會正式獨立建置時，直接將 `<module_code>_*` 程式與資料表搬移至目標部會專案，並刪除暫存檔。
