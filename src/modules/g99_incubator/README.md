# `g99_incubator` — 跨部會暫時孵化區

本目錄用於承接尚未獨立建置部會專案之急迫外部需求（Need-Driven）：
1. **命名規範**：所有腳本必須以全域唯一兩碼模組代號開頭（如 `tc10_transit.py`、`lb20_penalty.py`）。
2. **資料庫規範**：暫存資料統一寫入 `data/incubator.db`，資料表名稱必須加上 `<module_code>_` 前綴。
3. **移轉規範**：當對應部會正式獨立建置（如 `tw-motc-db`）時，直接將程式與資料表搬移過去，並更新 `module_need_requests` 狀態為 `MIGRATED`。
