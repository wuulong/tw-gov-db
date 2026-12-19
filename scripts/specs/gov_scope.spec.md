# gov_scope.py 規格書 (CGS v2.6 + TUI Scope)

## 1. 概述
`gov_scope.py` 為 `tw-gov-db`（台灣政府開放資料總樞紐）之鍵盤優先終端互動瞄準鏡，遵循 `tui-scope-architect` 規範與 CGS v2.6 標準。

## 2. 分頁架構（8-Tab 直達，0～7）
| 按鍵 | 分頁名稱 | 對應資料來源 / 模組 | `w` 鍵子視圖 |
| :---: | :--- | :--- | :--- |
| `0` | 總覽雷達 | 全庫 SQLite 水位與表筆數摘要 | - |
| `1` | G10 職掌法規 | `master_agencies.sqlite` (`agency_genealogy`, `agency_mandates`) & `local_gov_org.db` (`ministry_mandate_profiles`) | 機關系譜 / 部會職掌 |
| `2` | G20 空間索引 | `universal_keys.sqlite` (`admin_codes`, `zipcode_registry`) | 行政區碼 / 郵遞區號 |
| `3` | G30 水文索引 | `universal_keys.sqlite` (`river_registry`, `station_registry`) | 河川名錄 / 水文測站 |
| `4` | G40 法人公司 | `universal_keys.sqlite` (`corporate_registry`, `npo_registry`) | 公司登記 / NPO 名錄 |
| `5` | G50 時序歷法 | `universal_keys.sqlite` (`calendar_registry`) | 曆法對照 |
| `6` | G01 研究報告 | `report_index.sqlite` (`report_index`, `sys_namespace_status`) | 報告清冊 / 命名空間 |
| `7` | G99 地方組織 | `local_gov_org.db` (`local_gov_nodes`, `kg_nodes`) | 地方政府節點 / KG 節點 |

## 3. CLI 與快捷鍵契約
- **CLI 參數**：`--tab <0..7>`、`--snapshot`（靜態渲染後退出）、`--limit <N>`、`--json`
- **互動快捷鍵**：`0`~`7` 切頁、`j`/`k` 導航、`H`/`L` 翻頁、`w` 切換子視圖、`/` 搜尋、`r` 重載、`o` 沉浸筆記（協議 A）、`p` 開啟檔案/目錄（協議 B）、`q` 退出。
- **防錯位規範**：所有 Rich `Table.add_column` 強制 `no_wrap=True`；`tty.setraw()` 僅包住單次 `read_key()`。
