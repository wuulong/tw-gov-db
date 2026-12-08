"""權責重疊與「三不管地帶」診斷 (Jurisdiction Overlap & Gap Audit - Phase 2)."""

import json
import sqlite3
from collections import defaultdict
from typing import Any, Dict, List


def audit_jurisdiction(db_path: str, limit: int = 15) -> Dict[str, Any]:
    """掃描跨部會知識圖譜與處務規範，診斷權責重疊熱區與權責真空/孤立節點。"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        # 1. 權責重疊偵測 (依 TOPIC 統計共管部會與二級單位數)
        edges = conn.execute(
            "SELECT e.src_id, s.label AS topic_label, e.rel_type, e.dst_id, t.label AS target_label "
            "FROM kg_edges e "
            "LEFT JOIN kg_nodes s ON e.src_id = s.node_id "
            "LEFT JOIN kg_nodes t ON e.dst_id = t.node_id "
            "WHERE e.rel_type IN ('CO_REGULATES', 'CO_REGULATES_UNIT')"
        ).fetchall()

        topic_agencies: Dict[str, set] = defaultdict(set)
        topic_units: Dict[str, set] = defaultdict(set)
        topic_names: Dict[str, str] = {}

        for r in edges:
            tid = r["src_id"]
            topic_names[tid] = r["topic_label"] or tid.replace("TOPIC:", "")
            target = r["target_label"] or r["dst_id"]
            if r["rel_type"] == "CO_REGULATES":
                topic_agencies[tid].add(target)
            else:
                topic_units[tid].add(target)

        overlaps: List[Dict[str, Any]] = []
        for tid in topic_names:
            agencies = sorted(topic_agencies[tid])
            units = sorted(topic_units[tid])
            if len(agencies) >= 2 or len(units) >= 2:
                overlaps.append({
                    "topic": topic_names[tid],
                    "agency_count": len(agencies),
                    "unit_count": len(units),
                    "agencies": agencies,
                    "units": units[:8],
                })
        overlaps.sort(key=lambda x: (x["agency_count"], x["unit_count"]), reverse=True)

        # 2. 權責真空與孤立節點偵測
        l1_rows = conn.execute(
            "SELECT domain_code, agency_name FROM ministry_mandate_profiles WHERE level = 1"
        ).fetchall()
        l2_counts = {
            r["parent_code"]: r["cnt"]
            for r in conn.execute(
                "SELECT parent_code, COUNT(*) AS cnt FROM ministry_mandate_profiles WHERE level = 2 GROUP BY parent_code"
            ).fetchall()
        }
        l1_without_l2 = [
            {"domain_code": r["domain_code"], "agency_name": r["agency_name"]}
            for r in l1_rows
            if l2_counts.get(r["domain_code"], 0) == 0
        ]

        # 檢查沒有任何產業/業務標籤且非幕僚的 Level 2 單位
        l2_rows = conn.execute(
            "SELECT domain_code, agency_name, parent_code, attribute_json "
            "FROM ministry_mandate_profiles WHERE level = 2"
        ).fetchall()
        staff_kw = ("秘書", "人事", "政風", "主計", "會計")
        isolated_units: List[Dict[str, Any]] = []
        for r in l2_rows:
            if any(k in r["agency_name"] for k in staff_kw):
                continue
            try:
                attr = json.loads(r["attribute_json"] or "{}")
            except Exception:
                attr = {}
            inds = attr.get("jurisdiction_industries") or []
            mandates = attr.get("core_mandates") or []
            if not inds and not mandates:
                isolated_units.append({
                    "domain_code": r["domain_code"],
                    "agency_name": r["agency_name"],
                    "parent_code": r["parent_code"],
                })

        return {
            "summary": {
                "overlap_topics_count": len(overlaps),
                "l1_without_l2_count": len(l1_without_l2),
                "isolated_l2_units_count": len(isolated_units),
            },
            "overlaps": overlaps[:limit],
            "gaps": {
                "l1_without_l2": l1_without_l2[:limit],
                "isolated_l2_units": isolated_units[:limit],
            },
        }
    finally:
        conn.close()
