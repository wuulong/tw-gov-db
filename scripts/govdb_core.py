#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""govdb_core.py - tw-gov-db 資料庫查詢、組織樹、郵遞區號與統編解析核心"""

import os
import re
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Dict, List, Any, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "gov_master.db"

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

