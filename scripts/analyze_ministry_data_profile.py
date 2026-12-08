"""
[metadata]
name: analyze_ministry_data_profile
cgs_version: 2.6
spec: docs/specs/SPEC_local_gov_org_tree.md
manual: docs/manuals/analyze_ministry_data_profile.md
description: 統計指定中央部會於開放資料平台的機關與分類熱度，作為「處務規程 × 開放資料」業務模組藍圖設計依據。
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

__cli_spec_version__ = "2.6"

DEFAULT_GOV_DB = Path("/Users/wuulong/github/bmad-pa/external/gov_openapi_agent/gov_opendata_platform/gov_opendata_platform.db")


def analyze_ministry(ministry_name: str, db_path: Path = DEFAULT_GOV_DB) -> dict:
    if not db_path.exists():
        raise FileNotFoundError(f"找不到資料庫: {db_path}")

    conn = sqlite3.connect(db_path)
    total = conn.execute(
        "SELECT COUNT(*) FROM open_data_catalog WHERE 提供機關 LIKE ?",
        (f"%{ministry_name}%",),
    ).fetchone()[0]

    by_provider = conn.execute(
        """SELECT 提供機關, COUNT(*) AS cnt
           FROM open_data_catalog
           WHERE 提供機關 LIKE ?
           GROUP BY 提供機關
           ORDER BY cnt DESC
           LIMIT 15""",
        (f"%{ministry_name}%",),
    ).fetchall()

    by_category = conn.execute(
        """SELECT 服務分類, COUNT(*) AS cnt
           FROM open_data_catalog
           WHERE 提供機關 LIKE ?
           GROUP BY 服務分類
           ORDER BY cnt DESC
           LIMIT 10""",
        (f"%{ministry_name}%",),
    ).fetchall()
    conn.close()

    return {
        "ministry": ministry_name,
        "total_datasets": total,
        "top_providers": [{"provider": p, "count": c} for p, c in by_provider],
        "top_categories": [{"category": cat or "未分類", "count": c} for cat, c in by_category],
    }


def main():
    parser = argparse.ArgumentParser(description="分析部會開放資料熱度分布")
    parser.add_argument("ministry", help="部會名稱關鍵字（如：交通部、勞動部）")
    parser.add_argument("-j", "--json", action="store_true", help="JSON 輸出")
    args = parser.parse_args()

    try:
        res = analyze_ministry(args.ministry)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"📊 {res['ministry']} 開放資料熱度分析 (總計 {res['total_datasets']} 筆)")
            print("\n[Top 所屬機關]")
            for item in res["top_providers"]:
                print(f"  - {item['provider']}: {item['count']} 筆")
            print("\n[Top 業務分類]")
            for item in res["top_categories"]:
                print(f"  - {item['category']}: {item['count']} 筆")
    except Exception as e:
        print(f"錯誤: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
