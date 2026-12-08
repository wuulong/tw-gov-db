"""法規修正的連鎖衝擊半徑 (Regulatory Blast Radius - Phase 4)."""

import sqlite3
from collections import deque
from typing import Any, Dict, List, Set


def compute_blast_radius(db_path: str, law_query: str, max_depth: int = 2) -> Dict[str, Any]:
    """從目標法規出發執行有向圖 BFS，計算受影響的法規、部會與二級單位。"""
    kw = law_query.strip()
    if not kw:
        return {"query": law_query, "seed_nodes": [], "impacted_nodes": [], "impact_paths": []}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        seeds = [
            dict(r)
            for r in conn.execute(
                "SELECT node_id, node_type, label FROM kg_nodes WHERE label LIKE ? OR node_id LIKE ? LIMIT 10",
                (f"%{kw}%", f"%{kw}%"),
            ).fetchall()
        ]
        if not seeds:
            return {"query": kw, "seed_nodes": [], "impacted_nodes": [], "impact_paths": []}

        # 預載所有邊與節點標籤
        node_labels = {
            r["node_id"]: {"node_type": r["node_type"], "label": r["label"]}
            for r in conn.execute("SELECT node_id, node_type, label FROM kg_nodes").fetchall()
        }
        adj: Dict[str, List[Dict[str, str]]] = {}
        for r in conn.execute("SELECT src_id, rel_type, dst_id, evidence FROM kg_edges").fetchall():
            adj.setdefault(r["src_id"], []).append({
                "target": r["dst_id"],
                "rel_type": r["rel_type"],
                "evidence": r["evidence"] or "",
            })

        visited: Set[str] = {s["node_id"] for s in seeds}
        queue = deque([(s["node_id"], 0) for s in seeds])
        impacted_nodes: List[Dict[str, Any]] = []
        impact_paths: List[Dict[str, Any]] = []

        while queue:
            curr_id, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for edge in adj.get(curr_id, []):
                nxt = edge["target"]
                nxt_meta = node_labels.get(nxt, {"node_type": "UNKNOWN", "label": nxt})
                curr_meta = node_labels.get(curr_id, {"node_type": "UNKNOWN", "label": curr_id})
                impact_paths.append({
                    "depth": depth + 1,
                    "from_label": curr_meta["label"],
                    "rel_type": edge["rel_type"],
                    "to_id": nxt,
                    "to_label": nxt_meta["label"],
                    "to_type": nxt_meta["node_type"],
                    "evidence": edge["evidence"],
                })
                if nxt not in visited:
                    visited.add(nxt)
                    impacted_nodes.append({
                        "node_id": nxt,
                        "node_type": nxt_meta["node_type"],
                        "label": nxt_meta["label"],
                        "depth": depth + 1,
                    })
                    queue.append((nxt, depth + 1))

        return {
            "query": kw,
            "max_depth": max_depth,
            "seed_nodes": seeds,
            "impacted_count": len(impacted_nodes),
            "impacted_nodes": impacted_nodes,
            "impact_paths": impact_paths[:30],
        }
    finally:
        conn.close()
