# 台灣地方政府組織圖架構規格書 (SPEC_local_gov_org_tree)

- **建立日期**：2026-12-06
- **狀態**：定案 (Approved)
- **目標**：建立結構化、可擴充且符合 DGS v2.0 規範之台灣地方政府組織樹（Single Source of Truth），支援後續自動化產出各縣市組織圖與跨系統查詢。

---

## 1. 組織階層定義（4 層樹狀結構）
依《地方制度法》劃分：
- **Level 0（根節點）**：中華民國地方自治團體 (`TW-LOCAL-ROOT`)
- **Level 1（縣市層）**：22 個地方政府
  - `special_municipality`（直轄市，6）：臺北市、新北市、桃園市、臺中市、臺南市、高雄市
  - `provincial_city`（市，3）：基隆市、新竹市、嘉義市
  - `county`（縣，13）：新竹縣、苗栗縣、彰化縣、南投縣、雲林縣、嘉義縣、屏東縣、宜蘭縣、花蓮縣、臺東縣、澎湖縣、金門縣、連江縣
- **Level 2（一級機關 / 府內單位）**：各縣市政府下轄之局、處、委員會
- **Level 3（二級機關與基層行政區）**：區公所 / 鄉鎮市公所、警察分局、衛生所、稅務/戶政/地政等所屬二級機關

---

## 2. 資料模型（DGS v2.0 相容）
每個節點具備以下標準欄位：
- `node_id` (str, PK)：唯一識別碼（例：`TW-LOCAL-TPE`）
- `parent_id` (str)：父節點 `node_id`
- `name` (str)：機關全銜（例：`臺北市政府`）
- `short_name` (str)：簡稱（例：`臺北市`）
- `county_city` (str)：所屬縣市（例：`臺北市`）
- `gov_type` (str)：`special_municipality` | `provincial_city` | `county`
- `level` (int)：`0` | `1` | `2` | `3`
- `org_category` (str)：`root` | `local_government` | `executive_unit` | `first_tier_agency` | `second_tier_agency` | `district_office`
- `attribute_json` (dict)：彈性擴充欄位（法源依據、員額、備註等）

---

## 3. 檔案落點規範
- **真值來源 (SSOT)**：`data/org_tree/local_gov_level1.json`（後續 Level 2/3 可按縣市拆分存放）
- **視覺化報告**：`docs/reports/org_charts/`
