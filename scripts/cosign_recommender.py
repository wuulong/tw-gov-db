"""公文會辦與請購簽核自動推薦 (Co-sign & Routing Recommendation - Phase 3)."""

import json
from collections import Counter
from typing import Any, Dict, List

from authority_resolver import resolve_authority
from scripts.aacp.db import get_connection


def recommend_cosign(db_path: str, summary_text: str, limit: int = 8) -> Dict[str, Any]:
    """依據公文主旨或採購摘要，自動推薦主辦司署、應會辦單位與法規依據。"""
    text = summary_text.strip()
    if not text:
        return {"query": summary_text, "lead_unit": None, "cosign_units": [], "rule_matches": []}

    auth = resolve_authority(db_path, text, limit=limit * 2)

    # 呼叫 AACP MATCH_CROSS_MINISTRY_RULE UDF
    rule_matches: List[Dict[str, Any]] = []
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT MATCH_CROSS_MINISTRY_RULE(?)", (text,)).fetchone()
        if row and row[0]:
            parsed = json.loads(row[0])
            if isinstance(parsed, list):
                rule_matches = parsed
    except Exception:
        pass
    finally:
        conn.close()

    # 計分排序主辦與會辦單位
    unit_scores: Counter = Counter()
    unit_meta: Dict[str, Dict[str, str]] = {}

    for u in auth.get("units", []):
        uname = u["unit_name"]
        unit_scores[uname] += 3
        unit_meta[uname] = {"unit_name": uname, "parent_code": u.get("parent_code", ""), "source": "處務職掌"}

    for e in auth.get("co_regulates", []):
        if e.get("rel_type") == "CO_REGULATES_UNIT":
            uname = e.get("dst_label") or e["dst_id"]
            unit_scores[uname] += 2
            if uname not in unit_meta:
                unit_meta[uname] = {"unit_name": uname, "parent_code": "", "source": "跨部會共管圖譜"}

    ranked_units = [
        {**unit_meta[uname], "score": score}
        for uname, score in unit_scores.most_common(limit)
    ]

    lead_unit = ranked_units[0] if ranked_units else None
    cosign_units = ranked_units[1:] if len(ranked_units) > 1 else []

    return {
        "query": text,
        "lead_unit": lead_unit,
        "cosign_units": cosign_units,
        "primary_agencies": auth.get("primary_agencies", [])[:limit],
        "rule_matches": rule_matches[:limit],
        "evidence": auth.get("evidence", [])[:limit],
    }
