#!/usr/bin/env python3
"""
[metadata]
cgs_version: 2.6
spec: scripts/specs/gov_org_tree.spec.md
manual: scripts/manuals/gov_org_tree.md
description: 從開放資料政府機關唯一識別代碼(OID)萃取政府組織架構樹 (CGS v2.6)
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

__cli_spec_version__ = "2.6"
__version__ = "1.0.0"

DEFAULT_CSV_REL = Path("data/open-data/downloads/政府機關唯一識別代碼(OID)_1.csv")


def find_default_csv() -> Optional[Path]:
    cur = Path(__file__).resolve()
    for parent in cur.parents:
        candidate = parent / DEFAULT_CSV_REL
        if candidate.is_file():
            return candidate
    return None


def load_oid_records(csv_path: Path) -> Dict[str, Dict[str, str]]:
    records: Dict[str, Dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            oid = (row.get("OID") or row.get("oid") or "").strip()
            name = (row.get("OrgName") or row.get("機關名稱") or "").strip()
            if not oid or not name:
                continue
            records[oid] = {
                "oid": oid,
                "name": name,
                "org_code": (row.get("OrgCode") or row.get("機關代號") or "").strip(),
                "tel": (row.get("TEL") or row.get("電話") or "").strip(),
                "address": (row.get("Address") or row.get("地址") or "").strip(),
                "dn": (row.get("DN") or "").strip(),
            }
    return records


def build_children_map(records: Dict[str, Dict[str, str]]) -> Dict[str, List[str]]:
    children: Dict[str, List[str]] = defaultdict(list)
    for oid in records:
        if "." not in oid:
            continue
        parts = oid.split(".")
        parent_oid = ""
        for i in range(len(parts) - 1, 0, -1):
            cand = ".".join(parts[:i])
            if cand in records:
                parent_oid = cand
                break
        children[parent_oid].append(oid)
    return children


def render_text_tree(
    records: Dict[str, Dict[str, str]],
    children: Dict[str, List[str]],
    root_oid: str = "",
) -> str:
    lines: List[str] = []
    if not root_oid:
        lines.append("中華民國")
        for top_oid in children.get("", []):
            lines.append(f"-- {records[top_oid]['name']}")
            _walk_text(top_oid, 0, records, children, lines)
    else:
        lines.append(f"-- {records[root_oid]['name']} ({root_oid})")
        _walk_text(root_oid, 0, records, children, lines)
    return "\n".join(lines)


def _walk_text(
    oid: str,
    depth: int,
    records: Dict[str, Dict[str, str]],
    children: Dict[str, List[str]],
    lines: List[str],
) -> None:
    prefix = "   " + "|   " * depth + "|-- "
    for child_oid in children.get(oid, []):
        lines.append(f"{prefix}{records[child_oid]['name']}")
        _walk_text(child_oid, depth + 1, records, children, lines)


def build_json_tree(
    oid: str,
    records: Dict[str, Dict[str, str]],
    children: Dict[str, List[str]],
) -> Dict[str, Any]:
    node = dict(records[oid])
    node["children"] = [build_json_tree(c, records, children) for c in children.get(oid, [])]
    return node


def flatten_subtree(
    oid: str,
    records: Dict[str, Dict[str, str]],
    children: Dict[str, List[str]],
    limit: Optional[int] = None,
) -> List[Dict[str, str]]:
    result: List[Dict[str, str]] = [records[oid]]
    for child_oid in children.get(oid, []):
        if limit is not None and len(result) >= limit:
            break
        result.extend(flatten_subtree(child_oid, records, children, limit=None if limit is None else limit - len(result)))
    return result[:limit] if limit is not None else result


def resolve_target_oid(target: str, records: Dict[str, Dict[str, str]]) -> Optional[str]:
    if target in records:
        return target
    for oid, info in records.items():
        if info["name"] == target:
            return oid
    for oid, info in records.items():
        if target in info["name"]:
            return oid
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="從 OID 開放資料萃取政府組織架構樹 (CGS v2.6)")
    parser.add_argument("--csv", type=Path, help="OID CSV 路徑")
    parser.add_argument("-j", "--json", action="store_true", help="以 JSON 格式輸出")
    parser.add_argument("--stream", action="store_true", help="啟用 NDJSON 即時串流輸出")
    parser.add_argument("-q", "--quiet", action="store_true", help="極簡模式輸出")
    parser.add_argument("-n", "--limit", type=int, help="限制回傳筆數")
    sub = parser.add_subparsers(dest="command", required=True)

    p_export = sub.add_parser("export", help="匯出完整政府組織架構_全.txt")
    p_export.add_argument("-o", "--output", type=Path, help="輸出檔案路徑")

    p_tree = sub.add_parser("tree", help="查詢指定機關名稱或 OID 的子組織樹")
    p_tree.add_argument("target", help="機關名稱或 OID")

    sub.add_parser("version", help="顯示版本與 CGS 規格資訊")
    sub.add_parser("schema", help="顯示輸出欄位 Schema")

    args = parser.parse_args()

    if args.command == "version":
        payload = {"tool": "gov_org_tree.py", "version": __version__, "cgs_version": __cli_spec_version__}
        print(json.dumps(payload, ensure_ascii=False) if (args.json or args.stream) else f"gov_org_tree.py v{__version__} (CGS v{__cli_spec_version__})")
        return

    if args.command == "schema":
        schema = {"fields": ["oid", "name", "org_code", "tel", "address", "dn", "children"]}
        print(json.dumps(schema, ensure_ascii=False, indent=2))
        return

    csv_path = args.csv or find_default_csv()
    if not csv_path or not csv_path.is_file():
        print("錯誤：找不到政府機關唯一識別代碼(OID)_1.csv，請使用 --csv 指定路徑", file=sys.stderr)
        sys.exit(1)

    records = load_oid_records(csv_path)
    children = build_children_map(records)

    if args.command == "export":
        text = render_text_tree(records, children)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
            if not args.quiet:
                print(f"Exported {len(records)} agencies to {args.output}")
        else:
            print(text)
    elif args.command == "tree":
        target_oid = resolve_target_oid(args.target, records)
        if not target_oid:
            msg = {"error": f"找不到機關: {args.target}"}
            print(json.dumps(msg, ensure_ascii=False) if (args.json or args.stream) else f"找不到機關: {args.target}", file=sys.stderr)
            sys.exit(1)
        if args.stream:
            for item in flatten_subtree(target_oid, records, children, limit=args.limit):
                print(json.dumps(item, ensure_ascii=False))
        elif args.json:
            print(json.dumps(build_json_tree(target_oid, records, children), ensure_ascii=False, indent=2))
        else:
            print(render_text_tree(records, children, root_oid=target_oid))


if __name__ == "__main__":
    main()
