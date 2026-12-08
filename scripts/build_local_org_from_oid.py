"""
[metadata]
name: build_local_org_from_oid
cgs_version: 2.6
spec: docs/specs/SPEC_local_gov_org_tree.md
manual: docs/manuals/build_local_org_from_oid.md
description: 從政府機關唯一識別代碼 (OID) CSV 確定性萃取 22 縣市地方政府組織樹 (Level 1~3)，產出 JSON 與 Mermaid 組織圖。
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

__cli_spec_version__ = "2.6"

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OID_CSV = Path("/Users/wuulong/github/bmad-pa/data/open-data/downloads/政府機關唯一識別代碼(OID)_1.csv")
LEVEL1_JSON = BASE_DIR / "data" / "org_tree" / "local_gov_level1.json"
OUT_JSON = BASE_DIR / "data" / "org_tree" / "local_gov_org_from_oid.json"
CHARTS_DIR = BASE_DIR / "docs" / "reports" / "org_charts"


def norm_tai(s: str) -> str:
    return s.replace("台", "臺").strip()


def classify_org_node(name: str, oid_depth: int) -> tuple[int, str]:
    """依機關名稱與 OID 深度，精準判斷邏輯層級 (2 or 3) 與 org_category。"""
    if any(k in name for k in ("國民小學", "國民中學", "高級中學", "高級工業", "高級商業", "幼兒園", "實驗中學", "國小", "國中", "高中")):
        return 3, "school"
    if any(name.endswith(s) for s in ("區公所", "鄉公所", "鎮公所", "市公所")):
        return 3, "district_office"
    if oid_depth == 1:
        if any(k in name for k in ("分局", "衛生所", "戶政事務所", "地政事務所", "稅捐稽徵", "地方稅務", "殯葬", "風景區管理", "公有零售市場", "零售市場", "果菜市場", "肉品市場")):
            return 3, "second_tier_agency"
        return 2, "first_tier_agency"
    return 3, "second_tier_agency"


def extract_local_gov_from_oid(oid_csv: Path = DEFAULT_OID_CSV) -> dict:
    if not oid_csv.exists():
        raise FileNotFoundError(f"找不到 OID CSV: {oid_csv}")

    l1_data = json.loads(LEVEL1_JSON.read_text(encoding="utf-8"))
    l1_by_name = {n["name"]: n for n in l1_data["nodes"]}

    with oid_csv.open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    gov_roots = {}
    for r in rows:
        name = norm_tai(r.get("OrgName", ""))
        if name in l1_by_name and name not in gov_roots:
            oid = r["OID"].strip()
            gov_roots[name] = {
                "node_id": oid,
                "parent_id": "TW-LOCAL-ROOT",
                "name": name,
                "short_name": l1_by_name[name]["short_name"],
                "county_city": l1_by_name[name]["county_city"],
                "gov_type": l1_by_name[name]["gov_type"],
                "level": 1,
                "org_category": "local_government",
                "org_code": r.get("OrgCode", "").strip(),
                "dn": r.get("DN", "").strip(),
            }

    oid_to_gov = {v["node_id"]: k for k, v in gov_roots.items()}
    children_by_gov = defaultdict(list)

    for r in rows:
        oid = r.get("OID", "").strip()
        if not oid:
            continue
        for root_oid, gov_name in oid_to_gov.items():
            if oid == root_oid:
                continue
            if oid.startswith(root_oid + "."):
                rel_parts = oid[len(root_oid) + 1 :].split(".")
                oid_depth = len(rel_parts)
                org_name = norm_tai(r.get("OrgName", ""))
                logical_level, org_cat = classify_org_node(org_name, oid_depth)
                children_by_gov[gov_name].append({
                    "node_id": oid,
                    "parent_id": ".".join(oid.split(".")[:-1]),
                    "name": org_name,
                    "county_city": gov_roots[gov_name]["county_city"],
                    "level": logical_level,
                    "oid_depth": oid_depth,
                    "org_category": org_cat,
                    "org_code": r.get("OrgCode", "").strip(),
                    "dn": r.get("DN", "").strip(),
                })
                break

    result = {
        "schema_version": "1.1",
        "source_csv": str(oid_csv.name),
        "matched_level1_count": len(gov_roots),
        "missing_level1": [n for n in l1_by_name if n not in gov_roots],
        "governments": {},
    }

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    report_lines = [
        "# 地方政府 OID 組織圖萃取統計 (Level 1 ~ Level 3)",
        "",
        f"- **資料來源**：`{oid_csv.name}`",
        f"- **成功對齊 Level 1 縣市**：{len(gov_roots)} / 22",
        "",
        "| 縣市政府 | Level 2 (一級機關) | Level 3 區/鄉鎮市公所 | Level 3 二級機關 | Level 3 學校 |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]

    for gov_name in l1_by_name:
        root = gov_roots.get(gov_name)
        if not root:
            report_lines.append(f"| {gov_name} | 0 | 0 | 0 | 0 |")
            continue

        kids = children_by_gov[gov_name]
        l2 = [k for k in kids if k["level"] == 2]
        l3_dist = [k for k in kids if k["org_category"] == "district_office"]
        l3_sec = [k for k in kids if k["org_category"] == "second_tier_agency"]
        l3_sch = [k for k in kids if k["org_category"] == "school"]

        result["governments"][gov_name] = {
            "root": root,
            "counts": {
                "level2_first_tier": len(l2),
                "level3_district_office": len(l3_dist),
                "level3_second_tier": len(l3_sec),
                "level3_school": len(l3_sch),
            },
            "level2_nodes": l2,
            "level3_nodes": l3_dist + l3_sec + l3_sch,
        }

        report_lines.append(f"| {gov_name} | {len(l2)} | {len(l3_dist)} | {len(l3_sec)} | {len(l3_sch)} |")

        # 產出各縣市 Mermaid 組織圖 (含 Level 1 -> Level 2 + Level 3 區/鄉鎮市公所)
        chart_lines = [
            f"# {gov_name} 組織圖 (Level 1 ~ Level 3)",
            "",
            f"- **OID**：`{root['node_id']}`",
            f"- **一級機關 (Level 2)**：{len(l2)} | **區/鄉鎮市公所 (Level 3)**：{len(l3_dist)} | **二級機關 (Level 3)**：{len(l3_sec)} | **學校**：{len(l3_sch)}",
            "",
            "```mermaid",
            "flowchart LR",
            f'    ROOT["{gov_name}"]',
            '    L2["一級機關/單位"]',
            '    L3D["區/鄉鎮市公所"]',
            "    ROOT --> L2",
            "    ROOT --> L3D",
        ]
        for idx, node in enumerate(l2[:45]):
            safe_name = node["name"].replace('"', "'")
            chart_lines.append(f'    L2 --> A{idx}["{safe_name}"]')
        for idx, node in enumerate(l3_dist[:40]):
            safe_name = node["name"].replace('"', "'")
            chart_lines.append(f'    L3D --> D{idx}["{safe_name}"]')
        chart_lines.append("```")
        (CHARTS_DIR / f"{gov_name}_組織圖.md").write_text("\n".join(chart_lines) + "\n", encoding="utf-8")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = CHARTS_DIR / "地方政府_OID萃取統計.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    return {
        "matched_level1": len(gov_roots),
        "out_json": str(OUT_JSON),
        "report_path": str(report_path),
    }


def main():
    parser = argparse.ArgumentParser(description="從 OID CSV 萃取地方政府組織圖 (Level 1~3)")
    parser.add_argument("-j", "--json", action="store_true", help="JSON 輸出")
    args = parser.parse_args()

    try:
        res = extract_local_gov_from_oid()
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"萃取完成: {res}")
    except Exception as e:
        print(f"錯誤: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
