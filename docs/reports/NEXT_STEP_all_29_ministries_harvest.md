# Next Step：收割其餘 29 個中央部會 Level 2 (369 份規程) 並執行全臺 35 部會紅軍驗收

- **建立時間**：2026-12-08
- **前置背景**：已將其餘 29 個部會共 **369 份**組織法與處務規程（`scratch/gov_industry/<部會名稱>/*.txt`）推入 `./pa spooler` 佇列（`--type json --priority 2`）。

---

## 待執行跟進步驟（待 Spooler 全部完成後）

1. **確認 Spooler 佇列歸零**：
   ```bash
   ./pa spooler status
   ```
   確認 `PENDING` 與 `PROCESSING` 皆為 `0`。

2. **統一收割 29 個部會 Level 2 產出並清洗幕僚單位**：
   - 解析 `/tmp/AI_摘要_*.md`，將每個部會的 `divisions` 與 `industries` 寫入 `events-2026Q3/gov-db-in/tw-gov-db/data/local_gov_org.db` 的 `ministry_mandate_profiles`（`level=2`, `parent_code=GOV-AXX`）。
   - 自動清洗內部幕僚單位（秘書/人事/政風/主計/會計），清空其 `jurisdiction_industries`。

3. **執行 Bottom-Up Rollup**：
   - 將各部會 Level 2 具體司處/署局與彙整管轄產業，向上回填至 Level 1 的 `suggested_modules[*].agencies` 與 `jurisdiction_industries`。
   - 同步更新 `docs/reports/org_charts/中央政府_部會子模組組織樹.txt`。

4. **全臺 35 部會紅軍最終驗收與 Commit**：
   - 執行紅軍物理稽核確認 35 個部會之 Level 1 與 Level 2 覆蓋率。
   - 於 `tw-gov-db` 執行 `git add` 與中文 `git commit`。
