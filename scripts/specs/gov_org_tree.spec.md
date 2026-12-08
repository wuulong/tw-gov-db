# gov_org_tree.py 規格書 (CGS v2.6)

- **cgs_version**: `2.6`
- **功能定位**: 從政府開放資料 `政府機關唯一識別代碼(OID)_1.csv` 解析 OID 階層，提供完整組織圖匯出與單一部會子樹查詢。
- **子命令**: `export`、`tree`、`version`、`schema`
- **共通 Flags**: `-j/--json`、`--stream`、`-q/--quiet`、`-n/--limit`
