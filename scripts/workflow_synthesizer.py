"""跨部會申辦時序路徑組裝 (Compliance Workflow DAG - Phase 5)."""

from typing import Any, Dict, List

from authority_resolver import resolve_authority
from cosign_recommender import recommend_cosign


def synthesize_workflow(db_path: str, topic: str, limit: int = 8) -> Dict[str, Any]:
    """依據申辦主題，組裝先找誰 ➔ 拿什麼依據 ➔ 再找誰的跨部會申辦時序 DAG。"""
    kw = topic.strip()
    if not kw:
        return {"topic": topic, "steps": []}

    auth = resolve_authority(db_path, kw, limit=limit)
    cosign = recommend_cosign(db_path, kw, limit=limit)

    steps: List[Dict[str, Any]] = []
    step_no = 1

    # Step 1: 主辦源頭審查
    lead = cosign.get("lead_unit")
    if lead:
        steps.append({
            "step": step_no,
            "stage": "前置受理與源頭審查",
            "agency_or_unit": lead["unit_name"],
            "action": "提出申請並取得初審／主管機關受理",
            "basis": lead.get("source", "處務職掌"),
        })
        step_no += 1

    # Step 2: 依 TRIGGERS 邊建立先後銜接步驟
    seen_edges = set()
    for e in auth.get("co_regulates", []):
        if e.get("rel_type") == "TRIGGERS":
            src_l = e.get("src_label") or e["src_id"]
            dst_l = e.get("dst_label") or e["dst_id"]
            key = (src_l, dst_l)
            if key in seen_edges:
                continue
            seen_edges.add(key)
            steps.append({
                "step": step_no,
                "stage": "跨部會法規連動銜接",
                "agency_or_unit": f"{src_l} ➔ {dst_l}",
                "action": "依前置審查結果辦理跨部會法規銜接或會同審查",
                "basis": e.get("evidence", "TRIGGERS"),
            })
            step_no += 1

    # Step 3: 其餘共管司署會辦
    cosign_units = [u["unit_name"] for u in cosign.get("cosign_units", [])[:5]]
    if cosign_units:
        steps.append({
            "step": step_no,
            "stage": "跨部會平行會辦",
            "agency_or_unit": "、".join(cosign_units),
            "action": "送請相關業務司署會辦確認（避免漏會）",
            "basis": "CO_REGULATES_UNIT",
        })
        step_no += 1

    # Step 4: 法規規則檢核
    if cosign.get("rule_matches"):
        steps.append({
            "step": step_no,
            "stage": "合規規則終審",
            "agency_or_unit": "跨部會合規規則引擎",
            "action": "確認符合全部跨部會規則後核發許可／登記",
            "basis": str(cosign["rule_matches"][0]),
        })

    return {
        "topic": kw,
        "total_steps": len(steps),
        "steps": steps,
    }
