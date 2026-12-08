# 中央部會藍圖先行與執掌 Profile 建構規格 (SPEC_ministry_blueprint_pipeline)

- **建立日期**：2026-12-08
- **定位**：`tw-gov-db` 全面性部會藍圖建構規範（一次性全面盤點與結構化建庫，無須獨立為 Skill）。

---

## 1. 核心原則
1. **框架先行、按需注水（Blueprint-First, Need-Driven）**：先在 `tw-gov-db` 產出全臺 35 個行政院二級機關的業務藍圖與執掌 Profile，外部專案有需求時再依藍圖建置對應子模組。
2. **Legacy Frozen**：既有已建置專案（`tw-moea-db`, `tw-moenv-db`, `tw-med-db`, `tw-moi-db`, `tw-agro-db`, `tw-fsc-db`）維持既有代號不變，大改時再對齊。
3. **全域唯一兩碼前綴**：所有新部會模組一律使用 `<2碼部會><2碼數字>`（登錄於 `data/org_tree/module_prefix_registry.json`），確保全域無歧義。

---

## 2. 四步驟建構管線（零雲端 Token）
1. **確定性熱度分析**：執行 `scripts/analyze_ministry_data_profile.py <部會名稱>`，從 `gov_opendata_platform.db` 取得機關與分類資料集分布。
2. **處務規程對照**：結合 `g10_cli.py` 確認本部業務司處與三級署局法定職掌。
3. **本地 LLM 受控萃取**：透過 `./pa spooler`（`gemma3`/`gemma4`）產出符合 `docs/specs/ministry_profile.schema.json` 的結構化 Profile JSON。
4. **DGS v2.0 落庫與組織樹同步**：將通過驗證的 Profile JSON 存入 SQLite `ministry_mandate_profiles.attribute_json`，並更新 `docs/reports/org_charts/中央政府_部會子模組組織樹.txt`。
