from pathlib import Path
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[metadata]
name: govdb_cli.py
title: 政府機關底座 DB 存取與對齊 CLI 工具 (GOV-DB CLI)
description: 提供查詢 master_agencies.sqlite 機關主檔、發布者別名對齊、組織樹導航與部會子專案部署狀態的 CGS v2.4 (Pipeline-Native) 標準 CLI/API 工具。
category: database
dependencies: sqlite3
spec: events-2026Q3/gov-db-in/sys_eng/02_specification/spec_cgs_v24_pipeline.md
manual: events-2026Q3/gov-db-in/tw-gov-db/README.md
compat: posix
"""


# --- HACP Layered Schema Hook (Dynamic Reflection) ---
def _hacp_layered_schema_hook() -> None:
    import argparse as _ap
    import json as _json
    import sys as _sys
    if len(_sys.argv) < 2 or _sys.argv[1] != "schema":
        return
    if "--json" not in _sys.argv and "-j" not in _sys.argv:
        return

    _cli = Path(__file__).stem
    _ver = "1.0.0"
    _args = [a for a in _sys.argv[2:] if not a.startswith("-")]
    _want_all = "--all" in _sys.argv

    def _extract(parser: _ap.ArgumentParser, prefix: str = "") -> dict:
        cmds = {}
        for action in getattr(parser, "_actions", []):
            if isinstance(action, _ap._SubParsersAction):
                for name, subp in action.choices.items():
                    full_name = f"{prefix}.{name}" if prefix else name
                    summary = subp.description or ""
                    for ca in getattr(action, "_choices_actions", []):
                        if ca.dest == name and ca.help:
                            summary = ca.help
                            break
                    props, req = {}, []
                    for a in getattr(subp, "_actions", []):
                        if isinstance(a, (_ap._HelpAction, _ap._SubParsersAction)):
                            continue
                        pname = a.dest
                        ptype = "string"
                        if a.type is int:
                            ptype = "integer"
                        elif a.type is float:
                            ptype = "number"
                        elif isinstance(a, (_ap._StoreTrueAction, _ap._StoreFalseAction)):
                            ptype = "boolean"
                        props[pname] = {"type": ptype, "description": a.help or ""}
                        if getattr(a, "required", False):
                            req.append(pname)
                    cmds[full_name] = (summary, props, req)
                    if any(isinstance(a, _ap._SubParsersAction) for a in getattr(subp, "_actions", [])):
                        cmds.update(_extract(subp, full_name))
        return cmds

    def _dynamic_parse(self, args=None, namespace=None):
        _cmds = _extract(self)
        if _args:
            _sub = _args[0]
            if _sub not in _cmds:
                print(_json.dumps({"error": f"找不到子命令: {_sub}", "cli": _cli}, ensure_ascii=False, indent=2))
                _sys.exit(1)
            _desc, _props, _req = _cmds[_sub]
            _ex = {"subcommand": _sub}
            for _rk in _req:
                _ex[_rk] = f"<{_rk}>"
            print(_json.dumps({"cli": _cli, "subcommand": _sub, "description": _desc, "input_schema": {"type": "object", "properties": _props, "required": _req}, "example": _ex}, ensure_ascii=False, indent=2))
            _sys.exit(0)
        if _want_all:
            _all = {k: {"cli": _cli, "subcommand": k, "description": v[0], "input_schema": {"type": "object", "properties": v[1], "required": v[2]}} for k, v in _cmds.items()}
            print(_json.dumps({"cli": _cli, "version": _ver, "subcommands": _all}, ensure_ascii=False, indent=2))
            _sys.exit(0)
        print(_json.dumps({"cli": _cli, "version": _ver, "subcommands": [{"name": k, "summary": v[0]} for k, v in _cmds.items()]}, ensure_ascii=False, indent=2))
        _sys.exit(0)

    _ap.ArgumentParser.parse_args = _dynamic_parse
# --- End HACP Layered Schema Hook ---

_hacp_layered_schema_hook()
import os
import sys
import json
import argparse
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any

# 顯式宣告 CGS 規格版號
__cli_spec_version__ = "2.4"

_VOL_MASTER_DB = Path("/Volumes/D2024/data/gov-db-in/db/master_agencies.sqlite")
try:
    _VOL_MASTER_DB_EXISTS = _VOL_MASTER_DB.exists()
except OSError:
    _VOL_MASTER_DB_EXISTS = False

env_db_dir = os.environ.get("HACP_DATA_DIR") or os.environ.get("GOV_DB_DIR")
if env_db_dir:
    DB_PATH = Path(env_db_dir) / "master_agencies.sqlite"
elif _VOL_MASTER_DB_EXISTS:
    DB_PATH = _VOL_MASTER_DB
else:
    DB_PATH = Path(__file__).resolve().parents[1] / "ontology" / "master_agencies.sqlite"

_log_file_handle = None



import select

def read_pipe_lines() -> List[str]:
    """當 sys.stdin 非 tty 且有輸入資料時自 stdin 讀取非空行字串列表 (Non-blocking)"""
    if not sys.stdin.isatty():
        try:
            rlist, _, _ = select.select([sys.stdin], [], [], 0.05)
            if rlist:
                raw = sys.stdin.read()
                return [line.strip() for line in raw.splitlines() if line.strip()]
        except Exception:
            pass
    return []


# --- CGS v2.4 觀察性與日誌工具區塊 ---
def init_log_file(log_file_path: Optional[str] = None) -> None:
    """初始化 --log-file 目錄與檔案 File Handle"""
    global _log_file_handle
    if not log_file_path:
        return

    if log_file_path == "AUTO":
        log_dir = os.path.join(os.getcwd(), "tmp", "logs")
        os.makedirs(log_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file_path = os.path.join(log_dir, f"govdb_cli_{timestamp}.log")
    else:
        log_dir = os.path.dirname(os.path.abspath(log_file_path))
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

    try:
        _log_file_handle = open(log_file_path, "a", encoding="utf-8")
        print(f"ℹ️ [INFO] Log 已自動同步記錄至: {log_file_path}", file=sys.stderr)
    except Exception as e:
        print(f"⚠️ [WARN] 無法開啟 Log 檔案 ({log_file_path}): {e}", file=sys.stderr)


def log_msg(level: str, message: str, verbose: bool = False, json_mode: bool = False) -> None:
    """CGS v2.4 統一結構化 Log 輸出函式 (100% 輸出至 sys.stderr)"""
    if level.upper() == "DEBUG" and not verbose:
        return

    if json_mode:
        log_entry = {
            "time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "level": level.upper(),
            "script": "govdb_cli.py",
            "message": message
        }
        formatted_str = json.dumps(log_entry, ensure_ascii=False, separators=(',', ':'))
    else:
        prefix_map = {
            "INFO": "ℹ️ [INFO] ",
            "WARN": "⚠️ [WARN] ",
            "ERROR": "❌ [ERROR] ",
            "DEBUG": "🔍 [DEBUG] "
        }
        prefix = prefix_map.get(level.upper(), "")
        formatted_str = f"{prefix}{message}"

    print(formatted_str, file=sys.stderr)
    if _log_file_handle:
        _log_file_handle.write(formatted_str + "\n")
        _log_file_handle.flush()


def get_schema() -> Dict[str, Any]:
    """回傳 AI 與主控 pa_cli.py 可讀之輸入/輸出 JSON Schema 與路由地圖"""
    return {
        "domain": "govdb",
        "cgs_spec": __cli_spec_version__,
        "title": "govdb_cli",
        "description": "政府機關底座 DB 存取與別名對齊 CLI 工具 (Pipeline-Native)",
        "commands": {
            "search": {"description": "搜尋機關主檔 (關鍵字/OID/機關代號, 支援 Pipe)", "aliases": ["find"], "params": ["query"]},
            "tree": {"description": "顯示指定機關組織樹 (含父與子機關, 支援 Pipe)", "aliases": ["hierarchy"], "params": ["target"]},
            "alias": {"description": "查詢開放資料發布單位別名對齊與 OID 映射 (支援 Pipe)", "aliases": ["align"], "params": ["publisher"]},
            "domains": {"description": "檢視已實體化展開之部會子專案 (支援 Pipe 篩選)", "aliases": ["list-domains"]},
            "stat": {"description": "顯示 DB 資料筆數與健康度指標統計", "aliases": ["metrics"]},
            "status": {"description": "掃描並顯示所有資料庫之 Table/View 筆數統計", "aliases": ["tables", "views"]},
            "resolve-tax-id": {"description": "跨部會統一編號路由查詢 (GOV-300 / GOV-A09 / GOV-A19 / GOV-A18, 支援 Pipe)", "aliases": ["tax-id"], "params": ["tax_id"]},
            "schema": {"description": "輸出 JSON Schema 與路由地圖"},
            "version": {"description": "顯示版本與 CGS 規範資訊"}
        },
        "flags": {
            "-j, --json": "單行緊湊 JSON 輸出 (Token-Saving)",
            "-q, --quiet": "極簡輸出 (僅印主要結果 ID/名稱)",
            "-v, --verbose": "詳細 Debug 日誌 (至 stderr)",
            "-n, --limit": "最多限制筆數",
            "--log-file": "指定 Log 日誌輸出路徑"
        }
    }


# --- 核心業務邏輯 API 區塊 (CGS v2.4 規定: 零 sys.exit(), 拋出 Exception) ---
def get_db_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """取得 sqlite3 資料庫連線"""
    if not db_path.exists():
        raise FileNotFoundError(f"底座 DB 檔案不存在: {db_path}")
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def search_agencies(query: str, limit: int = 20, db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    """依據關鍵字 (名稱/OID/OrgCode) 搜尋機關主檔"""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()
    pattern = f"%{query.strip()}%"
    cursor.execute("""
        SELECT agency_oid, org_code, agency_name, parent_oid, level_type, updated_at
        FROM master_agencies
        WHERE agency_name LIKE ? OR agency_oid LIKE ? OR org_code LIKE ?
        LIMIT ?
    """, (pattern, pattern, pattern, limit))
    results = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return results


def get_agency_tree(target: str, max_depth: int = 3, db_path: Path = DB_PATH) -> Dict[str, Any]:
    """獲取指定機關的樹狀階層資訊 (含父機關與子機關)"""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM master_agencies WHERE agency_name = ? OR agency_oid = ?", (target, target))
    node = cursor.fetchone()
    if not node:
        conn.close()
        raise ValueError(f"找不到指定機關: {target}")

    result = dict(node)
    
    if node["parent_oid"]:
        cursor.execute("SELECT agency_oid, agency_name FROM master_agencies WHERE agency_oid = ?", (node["parent_oid"],))
        parent = cursor.fetchone()
        result["parent"] = dict(parent) if parent else None
    else:
        result["parent"] = None

    cursor.execute("SELECT agency_oid, org_code, agency_name FROM master_agencies WHERE parent_oid = ?", (node["agency_oid"],))
    children = [dict(r) for r in cursor.fetchall()]
    result["children"] = children
    conn.close()
    return result


def search_publisher_alias(publisher_name: str, db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    """從開放資料發布單位別名表中查詢映射之 OID 與權威機關名稱"""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()
    pattern = f"%{publisher_name.strip()}%"
    cursor.execute("""
        SELECT a.alias_id, a.raw_publisher_name, a.mapped_agency_oid, a.confidence_score, m.agency_name
        FROM publisher_aliases a
        JOIN master_agencies m ON a.mapped_agency_oid = m.agency_oid
        WHERE a.raw_publisher_name LIKE ?
    """, (pattern,))
    results = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return results


def get_domain_deployments(db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    """獲取已註冊並實體展開之部會專案 (如 tw-agro-db) 清單"""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.domain_id, d.domain_name, d.root_agency_oid, m.agency_name as root_agency_name, d.repo_path, d.deployment_status
        FROM domain_deployments d
        LEFT JOIN master_agencies m ON d.root_agency_oid = m.agency_oid
    """)
    results = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return results


def get_db_stats(db_path: Path = DB_PATH) -> Dict[str, int]:
    """獲取底座 DB 各表格筆數與對齊統計"""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    stats = {}
    for table in ["master_agencies", "agency_mandates", "publisher_aliases", "domain_deployments"]:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            stats[table] = cursor.fetchone()[0]
        except sqlite3.OperationalError:
            stats[table] = 0

    cursor.execute("SELECT COUNT(*) FROM master_agencies WHERE parent_oid IS NOT NULL")
    stats["agencies_with_parent"] = cursor.fetchone()[0]
    conn.close()
    return stats


def get_db_status(db_dir: Optional[Path] = None) -> Dict[str, Any]:
    """動態掃描所有資料庫 (master_agencies, universal_keys) 內之所有 TABLE 與 VIEW 筆數"""
    if db_dir is None:
        db_dir = DB_PATH.parent

    target_dbs = ["master_agencies.sqlite", "universal_keys.sqlite"]
    db_results = {}

    for db_name in target_dbs:
        db_file = db_dir / db_name
        if not db_file.exists():
            db_results[db_name] = {"status": "NOT_FOUND", "objects": []}
            continue

        conn = sqlite3.connect(str(db_file))
        cursor = conn.cursor()
        cursor.execute("SELECT type, name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name")
        objects = []
        for obj_type, obj_name in cursor.fetchall():
            try:
                cursor.execute(f"SELECT COUNT(*) FROM \"{obj_name}\"")
                cnt = cursor.fetchone()[0]
            except Exception:
                cnt = -1
            objects.append({
                "type": obj_type.upper(),
                "name": obj_name,
                "count": cnt
            })
        conn.close()
        db_results[db_name] = {
            "status": "OK",
            "db_path": str(db_file),
            "objects": objects
        }

    return db_results


def search_zipcode(query_str: str, db_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """從 universal_keys.sqlite 的 zipcode_registry 與 admin_codes 查詢郵遞區號與行政區碼"""
    if db_dir is None:
        db_dir = DB_PATH.parent
    db_file = db_dir / "universal_keys.sqlite"
    if not db_file.exists():
        return []
    conn = sqlite3.connect(str(db_file))
    cursor = conn.cursor()
    pattern = f"%{query_str.strip()}%"
    cursor.execute("""
        SELECT z.zipcode, z.city_name, z.district_name, a.admin_code
        FROM zipcode_registry z
        LEFT JOIN admin_codes a ON z.city_name = a.city_name AND z.district_name = a.district_name
        WHERE (z.city_name || z.district_name) LIKE ? OR z.district_name LIKE ? OR z.zipcode LIKE ?
    """, (pattern, pattern, pattern))
    rows = cursor.fetchall()
    conn.close()
    return [{"zipcode": r[0], "city_name": r[1], "district_name": r[2], "admin_code": r[3] or ""} for r in rows]


def resolve_tax_id(tax_id: str) -> Dict[str, Any]:
    """跨部會統一編號路由查詢 (GOV-300 + GOV-A09 / GOV-A19 / GOV-A18)"""
    tid = tax_id.strip()
    result: Dict[str, Any] = {
        "tax_id": tid,
        "gov_300": {"found": False},
        "domains": {},
    }

    # 1. 查詢 GOV-300 universal_keys.sqlite (corporate_registry / npo_registry)
    uk_db = DB_PATH.parent / "universal_keys.sqlite"
    if not uk_db.exists():
        uk_db = Path(__file__).resolve().parents[1] / "data" / "universal_keys.sqlite"
    if uk_db.exists():
        conn = sqlite3.connect(str(uk_db))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        row = cur.execute(
            "SELECT tax_id, company_name, registered_address, admin_code FROM corporate_registry WHERE tax_id = ?",
            (tid,),
        ).fetchone()
        if row:
            result["gov_300"] = {"found": True, "table": "corporate_registry", **dict(row)}
        else:
            npo = cur.execute(
                "SELECT npo_id, npo_name, npo_type, city_name, address FROM npo_registry WHERE npo_id = ?",
                (tid,),
            ).fetchone()
            if npo:
                result["gov_300"] = {"found": True, "table": "npo_registry", **dict(npo)}
        conn.close()

    # 2. 透過 DomainRegistryResolver 路由至各部會 (GOV-A09, GOV-A19, GOV-A18)
    target_domains = {
        "GOV-A09": ("search", [tid, "-j"]),
        "GOV-A19": ("search", [tid, "-j"]),
        "GOV-A18": ("search", [tid, "-j"]),
    }
    cfg_path = Path(__file__).resolve().parents[1] / "domain_map_config.json"
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            raw_doms = cfg.get("domains", cfg) if isinstance(cfg, dict) else cfg
            items = raw_doms.values() if isinstance(raw_doms, dict) else raw_doms
            for d in items:
                if not isinstance(d, dict):
                    continue
                dcode = d.get("domain_code", "")
                cmds = d.get("cli_commands") or []
                if dcode and dcode not in target_domains and d.get("cli_entry_script"):
                    if "search" in cmds:
                        target_domains[dcode] = ("search", [tid, "-j"])
                    elif "query" in cmds:
                        target_domains[dcode] = ("query", [tid, "-j"])
        except Exception:
            pass
    try:
        tw_gov_root = Path(__file__).resolve().parents[1]
        if str(tw_gov_root) not in sys.path:
            sys.path.insert(0, str(tw_gov_root))
        from src.core.domain_registry_resolver import DomainRegistryResolver

        resolver = DomainRegistryResolver()
        for dom_code, (subcmd, cli_args) in target_domains.items():
            try:
                out = resolver.run_domain_cli(dom_code, subcmd, cli_args)
                result["domains"][dom_code] = {"status": "OK", "output": out}
            except Exception as exc:
                result["domains"][dom_code] = {"status": "UNAVAILABLE", "reason": str(exc)}
    except Exception as exc:
        for dom_code in target_domains:
            result["domains"][dom_code] = {"status": "RESOLVER_ERROR", "reason": str(exc)}

    return result


# --- CGS v2.4 CLI 進入點區塊 (只在此處呼叫 sys.exit) ---
def main():
    parent_parser = argparse.ArgumentParser(add_help=False)
    parent_parser.add_argument("-j", "--json", action="store_true", help="單行緊湊 JSON 輸出 (Token-Saving)")
    parent_parser.add_argument("-q", "--quiet", action="store_true", help="極簡輸出 (僅印主要結果 ID/名稱)")
    parent_parser.add_argument("-v", "--verbose", action="store_true", help="詳細 Debug 日誌 (至 stderr)")
    parent_parser.add_argument("--log-file", type=str, help="指定 Log 日誌輸出路徑")

    parser = argparse.ArgumentParser(
        description="政府機關底座 DB 存取與對齊 CLI 工具 (GOV-DB CLI v2.4 Pipeline-Native)",
        parents=[parent_parser],
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令 (search, tree, alias, domains, stat, schema, version)")

    # 1. search / find
    search_parser = subparsers.add_parser("search", aliases=["find"], parents=[parent_parser], help="搜尋機關主檔")
    search_parser.add_argument("query", nargs="?", default=None, help="搜尋關鍵字 (名稱/OID/機關代號)")
    search_parser.add_argument("-n", "--limit", type=int, default=20, help="最多顯示筆數")

    # 2. tree / hierarchy
    tree_parser = subparsers.add_parser("tree", aliases=["hierarchy"], parents=[parent_parser], help="顯示機關組織樹")
    tree_parser.add_argument("target", nargs="?", default=None, help="目標機關名稱或 OID")

    # 3. alias / align
    alias_parser = subparsers.add_parser("alias", aliases=["align"], parents=[parent_parser], help="查詢發布單位別名映射")
    alias_parser.add_argument("publisher", nargs="?", default=None, help="發布單位名稱關鍵字")

    # 4. domains / list-domains
    subparsers.add_parser("domains", aliases=["list-domains"], parents=[parent_parser], help="檢視已實體化展開之部會子專案")

    # 5. stat / metrics
    subparsers.add_parser("stat", aliases=["metrics"], parents=[parent_parser], help="顯示 DB 統計與指標")
    p_prof = subparsers.add_parser("profile", parents=[parent_parser], help="查詢部會執掌、業務特性與模組藍圖")
    p_prof.add_argument("keyword", nargs="?", default="", help="部會名稱、domain_code 或兩碼前綴")
    p_need = subparsers.add_parser("need", parents=[parent_parser], help="跨部會模組需求帳本 (add / list)")
    p_need.add_argument("action", choices=["add", "list"], help="動作: add | list")
    p_need.add_argument("target_module", nargs="?", default="", help="目標模組代號 (如 tc20, lb10)")
    p_need.add_argument("summary", nargs="?", default="", help="需求內容說明")
    p_need.add_argument("--from", dest="source_project", default="unknown", help="提出需求之來源專案")
    p_kg = subparsers.add_parser("kg", parents=[parent_parser], help="查詢跨部會知識圖譜 (CO_REGULATES / TRIGGERS / path)")
    p_kg.add_argument("keyword", nargs="?", default="", help="主題關鍵字、部會代號，或輸入 path")
    p_kg.add_argument("src", nargs="?", default="", help="path 模式起點 (如 GOV-A13)")
    p_kg.add_argument("dst", nargs="?", default="", help="path 模式終點 (如 GOV-A21)")

    p_who = subparsers.add_parser("who", parents=[parent_parser], help="查詢某件事情的主管機關與承辦二級單位")
    p_who.add_argument("query", help="事件或業務關鍵字 (如 食品、農地光電、醫療器材)")

    p_charter = subparsers.add_parser("charter", parents=[parent_parser], help="從 OID 解析處務規範（向上繼承/向下展開）或執行遺漏診斷")
    p_charter.add_argument("target", nargs="?", default="", help="OID 或 domain_code (如 GOV-A18)")
    p_charter.add_argument("--audit", action="store_true", help="掃描所有機關並列出缺少處務規範的遺漏節點")

    p_lineage = subparsers.add_parser("lineage", parents=[parent_parser], help="查詢組織沿革與舊法管轄權對齊 (SUCCEEDS)")
    p_lineage.add_argument("query", nargs="?", default="", help="舊機關或現制機關名稱 (如 環保署、農委會、營建署)")
    p_lineage.add_argument("--sync", action="store_true", help="同步組織沿革 SUCCEEDS 邊至知識圖譜")

    subparsers.add_parser("audit-jurisdiction", parents=[parent_parser], help="診斷跨部會權責重疊熱區與權責真空/孤立節點")

    p_cosign = subparsers.add_parser("cosign", parents=[parent_parser], help="公文會辦與請購簽核自動推薦 (主辦/會辦單位)")
    p_cosign.add_argument("text", help="公文主旨、計畫書摘要或採購需求描述")

    p_blast = subparsers.add_parser("blast", parents=[parent_parser], help="計算指定法規或主題修正的連鎖衝擊半徑 (BFS)")
    p_blast.add_argument("law", help="法規名稱或關鍵字 (如 食品安全衛生管理法、食品)")
    p_blast.add_argument("--depth", type=int, default=2, help="圖譜追蹤深度 (預設 2)")

    p_wf = subparsers.add_parser("workflow", parents=[parent_parser], help="組裝跨部會申辦時序路徑 (Compliance Workflow DAG)")
    p_wf.add_argument("topic", help="申辦主題 (如 食品、農地光電、醫療器材)")

    # 6. status / tables / views
    subparsers.add_parser("status", aliases=["tables", "views"], parents=[parent_parser], help="掃描並顯示所有資料庫之 Table/View 筆數統計")

    # 7. zipcode / search-zipcode
    zipcode_parser = subparsers.add_parser("zipcode", aliases=["search-zipcode"], parents=[parent_parser], help="查詢郵遞區號與行政區碼")
    zipcode_parser.add_argument("query", nargs="?", default=None, help="鄉鎮市區名稱或郵遞區號關鍵字")

    # 8. g01 / g10 / miner / report_miner
    subparsers.add_parser("g01", aliases=["g10", "miner", "report_miner"], parents=[parent_parser], help="G01 報告探勘與典藏庫狀態")

    # 9. schema
    subparsers.add_parser("schema", parents=[parent_parser], help="輸出 JSON Schema 與路由地圖")

    # 10. version
    subparsers.add_parser("version", parents=[parent_parser], help="顯示版本與 CGS 規範資訊")

    # 11. resolve-tax-id
    tax_parser = subparsers.add_parser("resolve-tax-id", aliases=["tax-id"], parents=[parent_parser], help="跨部會統一編號路由查詢")
    tax_parser.add_argument("tax_id", nargs="?", default=None, help="8 碼統一編號")

    args = parser.parse_args()

    if args.log_file:
        init_log_file(args.log_file)

    if not args.command:
        parser.print_help()
        sys.exit(0)

    cmd = args.command

    try:
        log_msg("DEBUG", f"發動子命令: {cmd}, 參數: {vars(args)}", verbose=args.verbose, json_mode=args.json)

        if cmd in ["version"]:
            ver_info = {
                "script": "govdb_cli.py",
                "version": "0.3.0",
                "cgs_spec": __cli_spec_version__,
                "db_path": str(DB_PATH)
            }
            if args.json:
                print(json.dumps(ver_info, ensure_ascii=False, separators=(',', ':')))
            else:
                print(f"🏛️ govdb_cli.py v0.3.0 (CGS Spec v{__cli_spec_version__})")

        elif cmd in ["schema"]:
            schema_data = get_schema()
            if args.json:
                print(json.dumps(schema_data, ensure_ascii=False, separators=(',', ':')))
            else:
                print(json.dumps(schema_data, ensure_ascii=False, indent=2))

        elif cmd in ["status", "tables", "views"]:
            status_data = get_db_status()
            if args.json:
                print(json.dumps(status_data, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for db_name, res in status_data.items():
                    for obj in res.get("objects", []):
                        print(f"{db_name}:{obj['type']}:{obj['name']}:{obj['count']}")
            else:
                print("📊 tw-gov-db 全資料庫 Table & View 物件與筆數統計:", file=sys.stderr)
                for db_name, res in status_data.items():
                    if res["status"] != "OK":
                        print(f"\n 📁 [{db_name}] ❌ 檔案不存在", file=sys.stderr)
                        continue
                    print(f"\n 📁 [{db_name}] ({len(res['objects'])} 個物件):", file=sys.stderr)
                    for obj in res["objects"]:
                        badge = "📋 [TABLE]" if obj["type"] == "TABLE" else "👁️ [VIEW]"
                        print(f"   └── {badge} {obj['name']}: {obj['count']:,} 筆", file=sys.stderr)

        elif cmd in ["search", "find"]:
            queries = []
            if args.query:
                queries.append(args.query)
            else:
                queries.extend(read_pipe_lines())

            if not queries:
                log_msg("ERROR", "未提供 search 關鍵字，且 stdin 管道亦無資料！", verbose=True, json_mode=args.json)
                sys.exit(1)

            all_data = []
            for q in queries:
                res = search_agencies(q, limit=args.limit)
                all_data.extend(res)

            if args.json:
                print(json.dumps(all_data, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for item in all_data:
                    print(item['agency_oid'])
            else:
                print(f"🔍 搜尋結果 ({len(all_data)} 筆):", file=sys.stderr)
                for item in all_data:
                    print(f" • [{item['org_code'] or '無程式碼'}] {item['agency_name']} (OID: {item['agency_oid']})")

        elif cmd in ["g10", "miner", "report_miner"]:
            gov_src = str(Path(__file__).resolve().parents[1] / "src")
            if gov_src not in sys.path:
                sys.path.insert(0, gov_src)
            from modules.g10_report_miner.g10_core import get_db_summary
            summary = get_db_summary()
            if args.json:
                print(json.dumps(summary, ensure_ascii=False, separators=(',', ':')))
            else:
                print(f"📊 G10 gov-report-miner 狀態摘要: 報告索引 {summary['total_reports']} 筆, 已快取 {summary['cached_reports']} 筆, 暫存 {summary['staged_reports']} 筆")

        elif cmd in ["tree", "hierarchy"]:
            targets = []
            if args.target:
                targets.append(args.target)
            else:
                targets.extend(read_pipe_lines())

            if not targets:
                log_msg("ERROR", "未提供 tree 目標機關，且 stdin 管道亦無資料！", verbose=True, json_mode=args.json)
                sys.exit(1)

            trees = []
            for t in targets:
                try:
                    tree = get_agency_tree(t)
                    trees.append(tree)
                except ValueError as ve:
                    log_msg("WARN", str(ve), verbose=True, json_mode=args.json)

            if args.json:
                print(json.dumps(trees[0] if len(trees) == 1 and args.target else trees, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for tree in trees:
                    print(f"{tree['agency_name']}:{tree['agency_oid']}")
            else:
                for tree in trees:
                    print(f"🌳 組織樹: {tree['agency_name']} (OID: {tree['agency_oid']})")
                    if tree['parent']:
                        print(f" ⬆️ 上級機關: {tree['parent']['agency_name']} ({tree['parent']['agency_oid']})")
                    print(f" ⬇️ 下屬機關 ({len(tree['children'])} 個):")
                    for child in tree['children'][:15]:
                        print(f"   └── [{child['org_code'] or 'N/A'}] {child['agency_name']} ({child['agency_oid']})")
                    if len(tree['children']) > 15:
                        print(f"   ... (其餘 {len(tree['children']) - 15} 個省略)")

        elif cmd in ["alias", "align"]:
            publishers = []
            if args.publisher:
                publishers.append(args.publisher)
            else:
                publishers.extend(read_pipe_lines())

            if not publishers:
                log_msg("ERROR", "未提供 alias 發布單位關鍵字，且 stdin 管道亦無資料！", verbose=True, json_mode=args.json)
                sys.exit(1)

            all_aliases = []
            for p in publishers:
                aliases = search_publisher_alias(p)
                all_aliases.extend(aliases)

            if args.json:
                print(json.dumps(all_aliases, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for a in all_aliases:
                    print(f"{a['raw_publisher_name']}:{a['mapped_agency_oid']}")
            else:
                print(f"🏷️ 發布單位別名對齊結果 ({len(all_aliases)} 筆):", file=sys.stderr)
                for a in all_aliases:
                    print(f" • '{a['raw_publisher_name']}' ➔ {a['agency_name']} (OID: {a['mapped_agency_oid']}) [信心分數: {a['confidence_score']}]")

        elif cmd in ["domains", "list-domains"]:
            cfg_path = Path(__file__).resolve().parents[1] / "domain_map_config.json"
            if cfg_path.exists():
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                raw_domains = cfg.get("domains", cfg) if isinstance(cfg, dict) else cfg
                items = raw_domains.values() if isinstance(raw_domains, dict) else raw_domains
                domains = [
                    {
                        "domain_id": d.get("domain_code", d.get("domain_id", "")),
                        "domain_name": d.get("agency_name", d.get("domain_name", "")),
                        "root_agency_name": d.get("agency_name", d.get("root_agency_name", "")),
                        "root_agency_oid": d.get("oid", d.get("root_agency_oid", "")),
                        "repo_path": d.get("repo_path", ""),
                    }
                    for d in items
                    if isinstance(d, dict)
                ]
            else:
                domains = get_domain_deployments()
            pipe_filters = read_pipe_lines()
            if pipe_filters:
                filter_set = set(f.upper() for f in pipe_filters)
                domains = [d for d in domains if d['domain_id'].upper() in filter_set or any(f in d['domain_name'] for f in pipe_filters)]

            if args.json:
                print(json.dumps(domains, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for d in domains:
                    print(d['domain_id'])
            else:
                print(f"🌐 已實體化展開之部會專案 ({len(domains)} 個):")
                for d in domains:
                    print(f" • [{d['domain_id']}] {d['domain_name']} ➔ 根機關: {d['root_agency_name']} (OID: {d['root_agency_oid']}) [路徑: {d['repo_path']}]")

        elif cmd == "workflow":
            from workflow_synthesizer import synthesize_workflow
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            res = synthesize_workflow(str(org_db), args.topic, limit=getattr(args, "limit", 8))
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"🗺️ 跨部會申辦時序路徑：{res['topic']} (共 {res['total_steps']} 步驟)")
                for s in res["steps"]:
                    print(f"  Step {s['step']} [{s['stage']}] ➔ {s['agency_or_unit']}")
                    print(f"      動作：{s['action']} | 依據：{s['basis']}")
        elif cmd == "blast":
            from blast_radius import compute_blast_radius
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            res = compute_blast_radius(str(org_db), args.law, max_depth=args.depth)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"💥 連鎖衝擊半徑分析：{res['query']} (深度 {res.get('max_depth', 2)})")
                print(f"  起點節點：{len(res['seed_nodes'])} 個 | 受影響節點：{res.get('impacted_count', 0)} 個")
                for p in res.get("impact_paths", []):
                    print(f"  [L{p['depth']}] {p['from_label']} --({p['rel_type']})--> [{p['to_type']}] {p['to_label']} ({p['evidence']})")
        elif cmd == "cosign":
            from cosign_recommender import recommend_cosign
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            res = recommend_cosign(str(org_db), args.text, limit=getattr(args, "limit", 8))
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"📝 公文/採購會辦推薦：{res['query']}")
                if res["lead_unit"]:
                    lu = res["lead_unit"]
                    print(f"\n🎯 建議主辦單位：{lu['unit_name']} ({lu['source']}, 分數 {lu['score']})")
                if res["cosign_units"]:
                    print("\n🤝 建議會辦單位：")
                    for cu in res["cosign_units"]:
                        print(f"  - {cu['unit_name']} ({cu['source']}, 分數 {cu['score']})")
                if res["rule_matches"]:
                    print("\n⚖️ 跨部會法規規則依據：")
                    for rm in res["rule_matches"]:
                        print(f"  - {rm}")
        elif cmd == "audit-jurisdiction":
            from jurisdiction_auditor import audit_jurisdiction
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            res = audit_jurisdiction(str(org_db), limit=getattr(args, "limit", 15))
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                s = res["summary"]
                print(f"🔎 權責重疊與真空診斷：重疊主題 {s['overlap_topics_count']} 項 | 缺 Level 2 部會 {s['l1_without_l2_count']} 個 | 孤立業務單位 {s['isolated_l2_units_count']} 個")
                print("\n🔥 跨部會權責重疊熱區 (Top 10)：")
                for o in res["overlaps"][:10]:
                    print(f"  - 【{o['topic']}】{o['agency_count']} 部會 / {o['unit_count']} 司署：{', '.join(o['agencies'])}")
                if res["gaps"]["l1_without_l2"]:
                    print("\n⚠️ 尚無 Level 2 單位的部會：")
                    for g in res["gaps"]["l1_without_l2"]:
                        print(f"  - [{g['domain_code']}] {g['agency_name']}")
        elif cmd == "lineage":
            from org_lineage import resolve_lineage, sync_lineage_to_graph
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            if args.sync:
                sync_res = sync_lineage_to_graph(str(org_db))
                print(json.dumps(sync_res, ensure_ascii=False, indent=2) if args.json else f"✅ 已同步組織沿革至圖譜：{sync_res['edges_synced']} 條 SUCCEEDS 邊")
            else:
                res = resolve_lineage(str(org_db), args.query)
                if args.json:
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                else:
                    print(f"🏛️ 組織沿革查詢：{res['query']}")
                    for m in res["matches"]:
                        print(f"  - {m['legacy_name']} ➔ [{m['current_id']}] {m['current_name']} ({m['evidence']})")
        elif cmd == "charter":
            from charter_resolver import audit_charter_gaps, resolve_charter_by_oid
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            if args.audit or not args.target:
                res = audit_charter_gaps(str(org_db))
                if args.json:
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                else:
                    print(f"📊 處務規範遺漏診斷：共 {res['total_profiles']} 筆，已具備 {res['with_charter']} 筆")
                    print(f"  - 缺漏 Level 1 部會：{res['missing_l1_count']} 筆")
                    for m in res["missing_l1"][:10]:
                        print(f"    • [{m['domain_code']}] {m['agency_name']} (OID: {m['oid']})")
                    print(f"  - 缺漏 Level 2 單位：{res['missing_l2_count']} 筆")
            else:
                res = resolve_charter_by_oid(str(org_db), args.target)
                if args.json:
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                else:
                    print(json.dumps(res, ensure_ascii=False, indent=2))
        elif cmd == "who":
            from authority_resolver import resolve_authority
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            res = resolve_authority(str(org_db), args.query, limit=getattr(args, "limit", 10))
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"🔍 主管機關定位：{res['query']}")
                if res["primary_agencies"]:
                    print("\n🏛️ 中央主管部會：")
                    for a in res["primary_agencies"]:
                        print(f"  - [{a['domain_code']}] {a['agency_name']}")
                if res["units"]:
                    print("\n🏢 承辦二級單位（司/處/署）：")
                    for u in res["units"]:
                        print(f"  - [{u['parent_code']}] {u['unit_name']}")
                if res["co_regulates"]:
                    print("\n🕸️ 跨部會圖譜關聯：")
                    for e in res["co_regulates"]:
                        src_l = e.get("src_label") or e["src_id"]
                        dst_l = e.get("dst_label") or e["dst_id"]
                        print(f"  - ({e['rel_type']}) {src_l} ➔ {dst_l} [{e.get('evidence', '')}]")
        elif cmd == "kg":
            import sqlite3 as _sq
            from collections import deque as _deque
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            _conn = _sq.connect(org_db)
            kw = (args.keyword or "").strip()
            if kw == "path" and args.src and args.dst:
                all_edges = _conn.execute("SELECT src_id, rel_type, dst_id, evidence FROM kg_edges").fetchall()
                _conn.close()
                adj = {}
                for s, r, d, ev in all_edges:
                    adj.setdefault(s, []).append((r, d, ev))
                q = _deque([(args.src, [])])
                visited = {args.src}
                found_path = None
                while q:
                    cur, path = q.popleft()
                    if cur == args.dst:
                        found_path = path
                        break
                    for r, nxt, ev in adj.get(cur, []):
                        if nxt not in visited:
                            visited.add(nxt)
                            q.append((nxt, path + [{"src": cur, "rel": r, "dst": nxt, "evidence": ev}]))
                if args.json:
                    print(json.dumps({"src": args.src, "dst": args.dst, "path": found_path or []}, ensure_ascii=False))
                else:
                    if not found_path:
                        print(f"❌ 找不到從 {args.src} 到 {args.dst} 的路徑")
                    else:
                        print(f"🛤️ 跨部會圖譜路徑 ({len(found_path)} 跳): {args.src} -> {args.dst}")
                        for step in found_path:
                            print(f"  {step['src']} --[{step['rel']}]--> {step['dst']} ({step['evidence']})")
                return
            if kw:
                edges = _conn.execute(
                    "SELECT src_id, rel_type, dst_id, evidence FROM kg_edges WHERE src_id LIKE ? OR dst_id LIKE ? OR evidence LIKE ? LIMIT 30",
                    (f"%{kw}%", f"%{kw}%", f"%{kw}%"),
                ).fetchall()
            else:
                edges = _conn.execute("SELECT src_id, rel_type, dst_id, evidence FROM kg_edges LIMIT 30").fetchall()
            _conn.close()
            items = [{"src_id": r[0], "rel_type": r[1], "dst_id": r[2], "evidence": r[3]} for r in edges]
            if args.json:
                print(json.dumps(items, ensure_ascii=False, separators=(",", ":")))
            else:
                print(f"🕸️ 跨部會知識圖譜查詢 ({len(items)} 條邊):")
                for it in items:
                    print(f"  {it['src_id']} --[{it['rel_type']}]--> {it['dst_id']}  ({it['evidence']})")

        elif cmd == "need":
            import sqlite3 as _sq
            from datetime import datetime as _dt, timezone as _tz
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            _conn = _sq.connect(org_db)
            _conn.execute("""
                CREATE TABLE IF NOT EXISTS module_need_requests (
                    need_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_project TEXT NOT NULL,
                    target_module TEXT NOT NULL,
                    need_summary TEXT NOT NULL,
                    priority TEXT DEFAULT 'NORMAL',
                    status TEXT DEFAULT 'OPEN',
                    attribute_json TEXT DEFAULT '{}',
                    created_at TEXT
                )
            """)
            if args.action == "add":
                if not args.target_module or not args.summary:
                    print("add 需要提供 target_module 與 summary", file=sys.stderr)
                    sys.exit(1)
                now = _dt.now(_tz.utc).isoformat()
                _conn.execute(
                    "INSERT INTO module_need_requests (source_project, target_module, need_summary, created_at) VALUES (?, ?, ?, ?)",
                    (args.source_project, args.target_module.lower(), args.summary, now),
                )
                _conn.commit()
                res = {"status": "OPEN", "target_module": args.target_module.lower(), "source_project": args.source_project, "summary": args.summary}
                print(json.dumps(res, ensure_ascii=False) if args.json else f"✅ 已登記需求 [{args.target_module.lower()}] <- {args.source_project}: {args.summary}")
            else:
                rows = _conn.execute(
                    "SELECT need_id, target_module, source_project, need_summary, status, created_at FROM module_need_requests ORDER BY need_id DESC LIMIT 50"
                ).fetchall()
                items = [{"need_id": r[0], "target_module": r[1], "source_project": r[2], "summary": r[3], "status": r[4], "created_at": r[5]} for r in rows]
                if args.json:
                    print(json.dumps(items, ensure_ascii=False, separators=(",", ":")))
                else:
                    print(f"📋 跨部會模組需求帳本 (共 {len(items)} 筆):")
                    for it in items:
                        print(f"  #{it['need_id']} [{it['status']}] {it['target_module']} <- {it['source_project']} | {it['summary']}")
            _conn.close()

        elif cmd == "profile":
            import sqlite3 as _sq
            org_db = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
            if not org_db.exists():
                print("找不到 local_gov_org.db", file=sys.stderr)
                sys.exit(1)
            _conn = _sq.connect(org_db)
            kw = (args.keyword or "").strip()
            if kw:
                rows = _conn.execute(
                    "SELECT domain_code, prefix, agency_name, attribute_json FROM ministry_mandate_profiles WHERE agency_name LIKE ? OR domain_code LIKE ? OR prefix = ? OR attribute_json LIKE ?",
                    (f"%{kw}%", f"%{kw}%", kw.lower(), f"%{kw}%"),
                ).fetchall()
            else:
                rows = _conn.execute("SELECT domain_code, prefix, agency_name, attribute_json FROM ministry_mandate_profiles").fetchall()
            _conn.close()
            profiles = [{"domain_code": r[0], "prefix": r[1], "agency_name": r[2], "profile": json.loads(r[3] or "{}")} for r in rows]
            if args.json:
                print(json.dumps(profiles, ensure_ascii=False, separators=(",", ":")))
            else:
                for pr in profiles:
                    pf = pr["profile"]
                    print(f"🏛️ [{pr['domain_code']} / {pr['prefix']}] {pr['agency_name']}")
                    print(f"  業務特性: {', '.join(pf.get('business_traits', []))}")
                    print(f"  核心執掌: {' | '.join(pf.get('core_mandates', []))}")
                    mods = [f"{m['module_code']}:{m['title']}" for m in pf.get('suggested_modules', [])]
                    print(f"  建議模組: {', '.join(mods)}")

        elif cmd in ["stat", "metrics"]:
            stats = get_db_stats()
            if args.json:
                print(json.dumps(stats, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                print(json.dumps(stats, ensure_ascii=False, separators=(',', ':')))
            else:
                print("📊 master_agencies.sqlite 資料庫指標統計:")
                print(f" • 權威機關主檔 (master_agencies): {stats['master_agencies']} 筆")
                print(f" • 具備父階層綁定 (agencies_with_parent): {stats['agencies_with_parent']} 筆")
                print(f" • 開放資料發布單位別名 (publisher_aliases): {stats['publisher_aliases']} 筆")
                print(f" • 已實體展開部會專案 (domain_deployments): {stats.get('domain_deployments', 0)} 個")
                print(f" • 法規職掌條文 (agency_mandates): {stats['agency_mandates']} 筆")

        elif cmd in ["zipcode", "search-zipcode"]:
            query_terms = []
            if args.query:
                query_terms.append(args.query)
            else:
                query_terms.extend(read_pipe_lines())

            if not query_terms:
                log_msg("ERROR", "未提供 zipcode 查詢關鍵字，且 stdin 管道亦無資料！", verbose=True, json_mode=args.json)
                sys.exit(1)

            all_results = []
            for q in query_terms:
                res = search_zipcode(q)
                all_results.extend(res)

            if args.json:
                print(json.dumps(all_results, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for r in all_results:
                    print(f"{r['zipcode']}:{r['city_name']}{r['district_name']}")
            else:
                print(f"📮 郵遞區號與行政區碼查詢結果 ({len(all_results)} 筆):", file=sys.stderr)
                for r in all_results:
                    print(f" • [{r['zipcode']}] {r['city_name']}{r['district_name']} (行政區碼: {r['admin_code']})")

        elif cmd in ["resolve-tax-id", "tax-id"]:
            tax_ids = []
            if args.tax_id:
                tax_ids.append(args.tax_id.strip())
            else:
                tax_ids.extend(read_pipe_lines())

            if not tax_ids:
                log_msg("ERROR", "未提供統一編號，且 stdin 管道亦無資料！", verbose=True, json_mode=args.json)
                sys.exit(1)

            all_results = [resolve_tax_id(tid) for tid in tax_ids]
            if args.json:
                print(json.dumps(all_results, ensure_ascii=False, separators=(',', ':')))
            elif args.quiet:
                for r in all_results:
                    name = r.get("gov_300", {}).get("company_name") or "NOT_FOUND"
                    print(f"{r['tax_id']}:{name}")
            else:
                for r in all_results:
                    print(f"🏢 跨部會統編路由結果 [{r['tax_id']}]:")
                    print(f" • GOV-300 (通用基石): {r['gov_300']}")
                    for dom, info in r["domains"].items():
                        print(f" • {dom}: {info.get('status')}")

        sys.exit(0)

    except Exception as e:
        log_msg("ERROR", f"執行失敗: {e}", verbose=True, json_mode=args.json)
        if args.verbose:
            import traceback
            traceback.print_exc(file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
