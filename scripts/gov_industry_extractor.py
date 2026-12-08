#!/usr/bin/env python3
"""
[metadata]
cgs_version: 2.6
description: 跨部會子單位管轄產業萃取腳本 (整合組織樹 + law_db 處務規程 + ./pa spooler 本地模型佇列)
"""

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

__cli_spec_version__ = "2.6"

ROOT = Path(__file__).resolve().parents[4]
LAW_SCRIPTS = ROOT / "events-2026Q3" / "law_meta_in" / "scripts"
sys.path.insert(0, str(LAW_SCRIPTS))


def prepare_ministry(ministry: str, out_dir: Path, push_spooler: bool = False) -> List[Path]:
    from law_engine import list_laws

    rows = [
        r for r in list_laws(keyword=ministry, limit=200)
        if any(k in r["xml_law_name"] for k in ("處務規程", "組織規程", "組織法", "辦事細則"))
        and r["xml_law_name"] != "行政院組織法"
    ]
    target_dir = out_dir / ministry
    target_dir.mkdir(parents=True, exist_ok=True)

    created_files: List[Path] = []
    for r in rows:
        pcode = r["pcode"]
        name = r["xml_law_name"]
        summary = r.get("llm_summary") or ""
        schema_hint = json.dumps(
            {"pcode": pcode, "law_name": name, "divisions": [{"name": "組室名稱", "industries": ["管轄產業1", "管轄產業2"]}]},
            # 注意：請自動忽略秘書室/處、人事、政風、主計、會計等內部幕僚單位，只針對外部業務司處與署局萃取具體管轄產業。
            ensure_ascii=False,
        )
        prompt_text = (
            f"請根據以下台灣政府法規摘要，萃取出該機關與其內部單位所管轄的具體產業與核心業務，"
            f"並嚴格以 JSON 格式輸出：{schema_hint}。\n\n"
            f"法規摘要：\n{summary}\n"
        )
        fpath = target_dir / f"{pcode}_{name}.txt"
        fpath.write_text(prompt_text, encoding="utf-8")
        created_files.append(fpath)

    if push_spooler and created_files:
        for fpath in created_files:
            subprocess.run(
                ["./pa", "spooler", "push", str(fpath), "--batch", f"gov_industry_{ministry}"],
                cwd=str(ROOT),
                check=False,
            )

    # 自動在 next_step/ 建立接續指南
    next_step_dir = ROOT / "next_step"
    next_step_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%y%m%d_%H%M")
    ns_file = next_step_dir / f"{ts}_gov_industry_{ministry}.md"
    ns_file.write_text(
        f"# Next Step: {ministry} 管轄產業 Spooler 萃取接續指南\n\n"
        f"- **批次名稱**：`gov_industry_{ministry}`\n"
        f"- **素材數量**：{len(created_files)} 份（位於 `{target_dir}`）\n\n"
        f"## 接續步驟\n"
        f"1. 執行 `./pa spooler batches` 確認 `gov_industry_{ministry}` 是否全部完成。\n"
        f"2. 執行一鍵聚合產出報告：\n"
        f"   `/Users/wuulong/opt/anaconda3/envs/m2504/bin/python events-2026Q3/gov-db-in/tw-gov-db/scripts/gov_industry_extractor.py report \"{ministry}\"`\n",
        encoding="utf-8",
    )
    return created_files


def generate_report(ministry: str, out_file: Path) -> Dict[str, Any]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from gov_org_tree import build_children_map, find_default_csv, load_oid_records, resolve_target_oid

    spooler_db = ROOT / "data" / "local_llm_spooler.db"
    conn = sqlite3.connect(str(spooler_db))
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT output_path FROM task_queue WHERE batch_id = ? AND status = 'DONE'",
        (f"gov_industry_{ministry}",),
    ).fetchall()

    unit_industries: Dict[str, List[str]] = {}
    for r in rows:
        p = Path(r["output_path"]) if r["output_path"] else None
        text = p.read_text(encoding="utf-8", errors="ignore") if (p and p.is_file()) else ""
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            continue
        try:
            data = json.loads(m.group(0))
        except Exception:
            continue
        unit_name = re.sub(r"(處務規程|組織規程)$", "", data.get("law_name", "")).strip()
        inds = []
        for div in data.get("divisions", []):
            div_name = div.get("name", "")
            for ind in div.get("industries", []):
                inds.append(f"{ind}（{div_name}）" if div_name else ind)
        if unit_name and inds:
            unit_industries[unit_name] = inds
    conn.close()

    csv_path = find_default_csv()
    records = load_oid_records(csv_path)
    children = build_children_map(records)
    root_oid = resolve_target_oid(ministry, records)
    if not root_oid:
        raise ValueError(f"找不到部會: {ministry}")

    lines = [f"-- {records[root_oid]['name']} ({root_oid})"]

    def walk(oid: str, depth: int) -> None:
        prefix = "   " + "|   " * depth + "|-- "
        for ind in unit_industries.get(records[oid]["name"], []):
            lines.append(f"{prefix}[產業] {ind}")
        for c_oid in children.get(oid, []):
            lines.append(f"{prefix}{records[c_oid]['name']}")
            walk(c_oid, depth + 1)

    walk(root_oid, 0)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(lines), encoding="utf-8")
    return {"ministry": ministry, "lines": len(lines), "units_with_industries": len(unit_industries), "output": str(out_file)}


def main() -> None:
    parser = argparse.ArgumentParser(description="部會子單位管轄產業萃取工具 (CGS v2.6 + Spooler)")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "scratch" / "gov_industry", help="素材輸出目錄")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="萃取部會處務規程素材並選擇性推入 ./pa spooler")
    p_prep.add_argument("ministry", help="部會名稱（如：農業部、經濟部、內政部）")
    p_prep.add_argument("--push", action="store_true", help="自動執行 ./pa spooler push 排入本地模型佇列")

    p_rep = sub.add_parser("report", help="從 Spooler 結果聚合產出部會產業職掌樹")
    p_rep.add_argument("ministry", help="部會名稱（如：農業部、經濟部、內政部）")
    p_rep.add_argument("-o", "--output", type=Path, help="輸出檔案路徑")

    args = parser.parse_args()
    if args.command == "prepare":
        files = prepare_ministry(args.ministry, args.out_dir, push_spooler=args.push)
        print(json.dumps({"ministry": args.ministry, "prepared_count": len(files), "dir": str(args.out_dir / args.ministry)}, ensure_ascii=False))
    elif args.command == "report":
        out_path = args.output or (ROOT / "events-2026Q3" / "gov-db-in" / "docs" / "reports" / f"{args.ministry}_產業職掌樹.txt")
        res = generate_report(args.ministry, out_path)
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
