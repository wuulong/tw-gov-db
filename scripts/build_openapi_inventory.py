"""
[metadata]
name: build_openapi_inventory
cgs_version: 2.6
spec: docs/specs/build_openapi_inventory.spec.md
manual: docs/manuals/build_openapi_inventory.md
description: 比對政府 OpenAPI 機關清冊與現有規格檔，自動生成中央與地方政府 OpenAPI 盤點清冊。
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

__cli_spec_version__ = "2.6"

BASE_DIR = Path(__file__).resolve().parent.parent
SPECS_DIR = BASE_DIR / "openapi_specs"
REPORTS_DIR = BASE_DIR / "docs" / "reports"
DEFAULT_GOV_DB = Path("/Users/wuulong/github/bmad-pa/external/gov_openapi_agent/gov_opendata_platform/gov_opendata_platform.db")

# 已獨立建置的部會對照表
STANDALONE_REPOS = {
    "經濟部": "tw-moea-db",
}


def scan_existing_specs(specs_dir: Path) -> dict[str, dict]:
    """掃描 central/local/invalid 目錄下的規格檔，回傳檔名與狀態對應表。"""
    found = {}
    for sub in ("central", "local", "invalid"):
        sub_dir = specs_dir / sub
        if not sub_dir.exists():
            continue
        for f in sub_dir.iterdir():
            if f.is_file() and f.suffix in (".yaml", ".yml", ".json"):
                found[f.name] = {
                    "category": sub,
                    "path": f"openapi_specs/{sub}/{f.name}",
                    "status": "invalid" if sub == "invalid" else "valid",
                }
    return found


def match_spec_for_dept(platform_name: str, dept_unit: str, existing_specs: dict[str, dict]) -> dict | None:
    """根據平台名稱或機關單位名稱比對現有規格檔。"""
    candidates = []
    for raw in (platform_name, dept_unit):
        if not raw:
            continue
        cleaned = raw.replace("資料開放平台", "").replace("開放資料平台", "").replace("開放資料集", "").strip()
        if cleaned:
            candidates.append(cleaned)
        candidates.append(raw.strip())

    for fname, info in existing_specs.items():
        for cand in candidates:
            if cand and cand in fname:
                return {"filename": fname, **info}
    return None


def generate_inventory_reports(gov_db_path: Path = DEFAULT_GOV_DB) -> dict:
    """生成中央政府與地方政府 OpenAPI 盤點清冊。"""
    if not gov_db_path.exists():
        raise FileNotFoundError(f"找不到機關清冊資料庫: {gov_db_path}")

    existing_specs = scan_existing_specs(SPECS_DIR)
    conn = sqlite3.connect(gov_db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT platform_name, department_unit, is_central_unit, openapi_spec_url FROM openapi_dept ORDER BY id"
    ).fetchall()
    conn.close()

    central_lines = [
        "# 中央政府 OpenAPI 盤點清冊",
        "",
        f"- **自動生成時間**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- **說明**：`[x]` 表示已納管有效規格、`[!]` 表示規格異常隔離、`[ ]` 表示尚未納管。",
        "",
        "| 狀態 | 機關名稱 | 歸屬專案 / 檔案路徑 | 備註 |",
        "| :---: | :--- | :--- | :--- |",
    ]
    local_lines = [
        "# 地方政府 OpenAPI 盤點清冊",
        "",
        f"- **自動生成時間**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- **說明**：`[x]` 表示已納管有效規格、`[!]` 表示規格異常隔離、`[ ]` 表示尚未納管。",
        "",
        "| 狀態 | 機關名稱 | 歸屬專案 / 檔案路徑 | 備註 |",
        "| :---: | :--- | :--- | :--- |",
    ]

    stats = {"central_total": 0, "central_done": 0, "local_total": 0, "local_done": 0}

    for r in rows:
        name = (r["platform_name"] or r["department_unit"] or "").strip()
        dept_unit = (r["department_unit"] or "").strip()
        is_central = bool(r["is_central_unit"])

        matched = match_spec_for_dept(name, dept_unit, existing_specs)
        standalone = next((repo for k, repo in STANDALONE_REPOS.items() if k in name), None)

        if matched:
            if matched["status"] == "invalid":
                mark = "[!]"
                note = "規格異常隔離 (invalid)"
            else:
                mark = "[x]"
                note = f"獨立倉引用 ({standalone})" if standalone else "tw-gov-db 納管"
            path_str = matched["path"]
        else:
            mark = "[ ]"
            path_str = f"外部引用 ({standalone})" if standalone else "-"
            note = "待補齊規格"

        row_md = f"| {mark} | {name} | `{path_str}` | {note} |"
        if is_central:
            stats["central_total"] += 1
            if mark == "[x]":
                stats["central_done"] += 1
            central_lines.append(row_md)
        else:
            stats["local_total"] += 1
            if mark == "[x]":
                stats["local_done"] += 1
            local_lines.append(row_md)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    central_path = REPORTS_DIR / "中央政府_OpenAPI盤點清冊.md"
    local_path = REPORTS_DIR / "地方政府_OpenAPI盤點清冊.md"
    central_path.write_text("\n".join(central_lines) + "\n", encoding="utf-8")
    local_path.write_text("\n".join(local_lines) + "\n", encoding="utf-8")

    return {
        "central_report": str(central_path),
        "local_report": str(local_path),
        "stats": stats,
    }


def main():
    parser = argparse.ArgumentParser(description="生成中央與地方政府 OpenAPI 盤點清冊")
    parser.add_argument("-j", "--json", action="store_true", help="以 JSON 格式輸出結果")
    args = parser.parse_args()

    try:
        res = generate_inventory_reports()
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"已生成盤點清冊: {res['stats']}")
    except Exception as e:
        print(f"錯誤: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
