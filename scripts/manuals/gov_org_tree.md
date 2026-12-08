# gov_org_tree.py 操作手冊

`gov_org_tree.py` 遵循 CGS v2.6 規範，用於從 OID 開放資料萃取政府組織架構樹。

## 常用範例
```bash
# 查詢指定部會組織樹（文字 / JSON / NDJSON 串流）
python scripts/gov_org_tree.py tree "經濟部"
python scripts/gov_org_tree.py tree "經濟部" -j
python scripts/gov_org_tree.py tree "經濟部" --stream -n 5

# 匯出完整政府組織架構
python scripts/gov_org_tree.py export -o docs/政府組織架構_全.txt
```
