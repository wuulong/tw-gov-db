"""主管機關定位器 (Competent Authority Resolver)."""

import json
import sqlite3
from typing import Any, Dict, List


def resolve_authority(db_path: str, query: str, limit: int = 10) -> Dict[str, Any]:
    """依據事件或業務關鍵字，定位中央主管部會、承辦二級單位、共管機關與法規依據。"""
    kw = query.strip()
    if not kw:
        return {"query": query, "primary_agencies": [], "units": [], "co_regulates": [], "evidence": []}

    tokens = [t for t in kw.split() if t]
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        # 1. 查詢 kg_nodes 與 kg_edges (CO_REGULATES / CO_REGULATES_UNIT / TRIGGERS)
        like_clauses = ["(label LIKE ? OR node_id LIKE ?)"] * len(tokens)
        params: List[Any] = []
        for tok in tokens:
            like = f"%{tok}%"
            params.extend([like, like])

        nodes = [
            dict(r)
            for r in conn.execute(
                f"SELECT node_id, node_type, label FROM kg_nodes WHERE {' OR '.join(like_clauses)} LIMIT ?",
                params + [limit * 2],
            ).fetchall()
        ]
        node_ids = [n["node_id"] for n in nodes]

        co_regulates: List[Dict[str, Any]] = []
        evidence: List[str] = []
        if node_ids:
            ph = ",".join(["?"] * len(node_ids))
            edges = conn.execute(
                f"SELECT e.src_id, s.label AS src_label, e.rel_type, e.dst_id, t.label AS dst_label, e.evidence "
                f"FROM kg_edges e "
                f"LEFT JOIN kg_nodes s ON e.src_id = s.node_id "
                f"LEFT JOIN kg_nodes t ON e.dst_id = t.node_id "
                f"WHERE e.src_id IN ({ph}) OR e.dst_id IN ({ph}) LIMIT ?",
                node_ids + node_ids + [limit * 4],
            ).fetchall()
            for er in edges:
                d = dict(er)
                co_regulates.append(d)
                if d.get("evidence") and d["evidence"] not in evidence:
                    evidence.append(d["evidence"])

        # 2. 查詢 ministry_mandate_profiles (Level 1 部會與 Level 2 二級單位職掌)
        mp_clauses = ["(agency_name LIKE ? OR attribute_json LIKE ?)"] * len(tokens)
        mp_rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT domain_code, prefix, agency_name, level, parent_code, attribute_json "
                f"FROM ministry_mandate_profiles WHERE {' OR '.join(mp_clauses)} LIMIT ?",
                params + [limit * 3],
            ).fetchall()
        ]

        primary_agencies: List[Dict[str, Any]] = []
        units: List[Dict[str, Any]] = []
        seen_agencies = set()
        seen_units = set()

        for row in mp_rows:
            attr = {}
            try:
                attr = json.loads(row.get("attribute_json") or "{}")
            except Exception:
                pass
            mandate_summary = attr.get("mandate_summary") or attr.get("core_mandate") or ""
            if row.get("level") == 1:
                if row["domain_code"] not in seen_agencies:
                    seen_agencies.add(row["domain_code"])
                    primary_agencies.append({
                        "domain_code": row["domain_code"],
                        "agency_name": row["agency_name"],
                        "mandate_summary": mandate_summary,
                    })
            else:
                if row["domain_code"] not in seen_units:
                    seen_units.add(row["domain_code"])
                    units.append({
                        "domain_code": row["domain_code"],
                        "unit_name": row["agency_name"],
                        "parent_code": row.get("parent_code", ""),
                        "mandate_summary": mandate_summary,
                    })

        return {
            "query": kw,
            "primary_agencies": primary_agencies[:limit],
            "units": units[:limit],
            "co_regulates": co_regulates[:limit],
            "evidence": evidence[:limit],
        }
    finally:
        conn.close()
