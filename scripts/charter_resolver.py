"""階層式處務規範解析與遺漏診斷 (Hierarchical Charter Resolution & Gap Audit)."""

import json
import sqlite3
from typing import Any, Dict, List, Optional


def _parse_attr(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def _has_charter(attr: Dict[str, Any]) -> bool:
    """判斷該節點是否已具備處務規程/辦事細則資料。"""
    laws = attr.get("charter_laws") or attr.get("laws") or []
    mandates = attr.get("core_mandates") or []
    summary = attr.get("mandate_summary") or attr.get("core_mandate") or ""
    return bool(laws) or bool(mandates) or bool(summary.strip())


def resolve_charter_by_oid(db_path: str, oid_or_code: str) -> Dict[str, Any]:
    """從 OID 或 domain_code 解析處務規範（支援向上繼承與向下展開）。"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        target = conn.execute(
            "SELECT domain_code, prefix, agency_name, oid, level, parent_code, attribute_json "
            "FROM ministry_mandate_profiles WHERE oid = ? OR domain_code = ? LIMIT 1",
            (oid_or_code, oid_or_code),
        ).fetchone()

        if not target:
            return {"status": "not_found", "query": oid_or_code}

        t_dict = dict(target)
        t_attr = _parse_attr(t_dict.get("attribute_json"))
        resolution_path: List[Dict[str, Any]] = []

        # 1. 自身檢查
        if _has_charter(t_attr):
            resolution_path.append({
                "direction": "self",
                "domain_code": t_dict["domain_code"],
                "oid": t_dict["oid"],
                "agency_name": t_dict["agency_name"],
                "level": t_dict["level"],
                "charter_laws": t_attr.get("charter_laws") or t_attr.get("laws") or [],
                "mandate_summary": t_attr.get("mandate_summary") or t_attr.get("core_mandate") or "",
            })

        # 2. 向上繼承（若為 Level 2+ 或自身無完整處務規範，往上找 parent_code 或 OID 前綴）
        if t_dict.get("parent_code"):
            parent = conn.execute(
                "SELECT domain_code, prefix, agency_name, oid, level, attribute_json "
                "FROM ministry_mandate_profiles WHERE domain_code = ? LIMIT 1",
                (t_dict["parent_code"],),
            ).fetchone()
            if parent:
                p_dict = dict(parent)
                p_attr = _parse_attr(p_dict.get("attribute_json"))
                if _has_charter(p_attr):
                    resolution_path.append({
                        "direction": "upward_inherit",
                        "domain_code": p_dict["domain_code"],
                        "oid": p_dict["oid"],
                        "agency_name": p_dict["agency_name"],
                        "level": p_dict["level"],
                        "charter_laws": p_attr.get("charter_laws") or p_attr.get("laws") or [],
                        "mandate_summary": p_attr.get("mandate_summary") or p_attr.get("core_mandate") or "",
                    })

        # 3. 向下展開（若為 Level 1 部會，列出已具備獨立處務規範的下屬單位）
        children_with_charter: List[Dict[str, Any]] = []
        if t_dict.get("level") == 1:
            children = conn.execute(
                "SELECT domain_code, agency_name, oid, level, attribute_json "
                "FROM ministry_mandate_profiles WHERE parent_code = ?",
                (t_dict["domain_code"],),
            ).fetchall()
            for c in children:
                c_dict = dict(c)
                c_attr = _parse_attr(c_dict.get("attribute_json"))
                if _has_charter(c_attr):
                    children_with_charter.append({
                        "domain_code": c_dict["domain_code"],
                        "oid": c_dict["oid"],
                        "agency_name": c_dict["agency_name"],
                        "charter_laws": c_attr.get("charter_laws") or c_attr.get("laws") or [],
                    })

        return {
            "status": "resolved" if resolution_path else "missing_charter",
            "target": {
                "domain_code": t_dict["domain_code"],
                "oid": t_dict["oid"],
                "agency_name": t_dict["agency_name"],
                "level": t_dict["level"],
            },
            "resolution_path": resolution_path,
            "children_with_charter": children_with_charter,
        }
    finally:
        conn.close()


def audit_charter_gaps(db_path: str, limit: int = 30) -> Dict[str, Any]:
    """掃描所有已註冊機關/單位，找出缺少處務規範的遺漏節點。"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT domain_code, agency_name, oid, level, parent_code, attribute_json "
            "FROM ministry_mandate_profiles"
        ).fetchall()

        total = len(rows)
        has_self = 0
        missing_l1: List[Dict[str, Any]] = []
        missing_l2: List[Dict[str, Any]] = []

        for r in rows:
            d = dict(r)
            attr = _parse_attr(d.get("attribute_json"))
            if _has_charter(attr):
                has_self += 1
            else:
                item = {
                    "domain_code": d["domain_code"],
                    "oid": d["oid"],
                    "agency_name": d["agency_name"],
                    "parent_code": d.get("parent_code", ""),
                }
                if d.get("level") == 1:
                    missing_l1.append(item)
                else:
                    missing_l2.append(item)

        return {
            "total_profiles": total,
            "with_charter": has_self,
            "missing_l1_count": len(missing_l1),
            "missing_l2_count": len(missing_l2),
            "missing_l1": missing_l1[:limit],
            "missing_l2": missing_l2[:limit],
        }
    finally:
        conn.close()
