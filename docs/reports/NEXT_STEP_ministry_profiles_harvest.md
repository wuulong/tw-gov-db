# Next Step：收割 34 個中央部會 Spooler Profile 並入庫驗證

- **建立時間**：2026-12-08
- **前置背景**：已將 34 個待分析中央部會（`scratch/spooler_ministry_inputs/*.txt`）推入 `./pa spooler`（`#22134` 起），交由背景 `spooler worker` 進行本地 LLM 執掌與業務模組萃取。

---

## 待執行跟進步驟（待 Spooler 全部完成後）

1. **檢查佇列狀態**：
   ```bash
   ./pa spooler status
   ```
   確認 `PENDING` 與 `PROCESSING` 皆為 `0`。

2. **收割 Spooler 產出、Schema 驗證並寫入 DB**：
   - 解析 `/tmp/AI_摘要_*_GOV-*.md` 產出之 `core_mandates`、`business_traits`、`jurisdiction_industries`（管轄產業）、`suggested_modules`。
   - 依 `events-2026Q3/gov-db-in/tw-gov-db/docs/specs/ministry_profile.schema.json` 進行 `jsonschema` 驗證。
   - 寫入 `events-2026Q3/gov-db-in/tw-gov-db/data/local_gov_org.db` 的 `ministry_mandate_profiles` 表（`attribute_json` 欄位）。

3. **驗證 CLI 查詢與更新組織樹**：
   - 執行 `./pa gov profile 農業部`、`./pa gov profile 經濟部`、`./pa gov profile 交通部`（全量檢查）。
   - **重點檢核**：將農業部新產出之 Profile 與先前 `gov_industry_extractor.py` 產出之子產業做效果比較；確認業務模組與組織對應關係；檢查相關 CLI 工具是否更新到位。
   - 將 `docs/reports/org_charts/中央政府_部會子模組組織樹.txt` 同步更新為業務模組視圖。
   - 於 `tw-gov-db` 執行 `git add` 與 `git commit`。
