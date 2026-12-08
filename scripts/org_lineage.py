"""組織沿革與舊法管轄權對齊 (Temporal Org-Law Mapping - Phase 1)."""

import sqlite3
from typing import Any, Dict, List

# (舊機關名稱, 現制機關名稱, 改制年份, 備註)
LEGACY_ORG_SEED = [
    ("行政院農業委員會", "農業部", "2023", "農委會升格農業部"),
    ("行政院環境保護署", "環境部", "2023", "環保署升格環境部"),
    ("內政部營建署", "內政部國土管理署", "2023", "營建署改制國土管理署"),
    ("經濟部工業局", "經濟部產業發展署", "2023", "工業局改制產業發展署"),
    ("經濟部能源局", "經濟部能源署", "2023", "能源局改制能源署"),
    ("經濟部國際貿易局", "經濟部國際貿易署", "2023", "國貿局改制國際貿易署"),
    ("經濟部中小企業處", "經濟部中小及新創企業署", "2023", "中小企業處改制中小及新創企業署"),
    ("經濟部水利署", "經濟部水利署", "2023", "組織沿革對齊"),
    ("行政院衛生署", "衛生福利部", "2013", "衛生署升格衛生福利部"),
    ("行政院勞工委員會", "勞動部", "2014", "勞委會升格勞動部"),
    ("行政院文化建設委員會", "文化部", "2012", "文建會升格文化部"),
    ("科技部", "國家科學及技術委員會", "2022", "科技部改制國科會"),
    ("行政院國家科學委員會", "國家科學及技術委員會", "2014", "國科會改制沿革"),
    ("行政院原子能委員會", "核能安全委員會", "2023", "原能會改制核安會"),
    ("教育部體育署", "運動部", "2025", "體育署升格運動部"),
    ("行政院體育委員會", "運動部", "2013", "體委會併入教育部體育署後升格運動部"),
    ("行政院研究發展考核委員會", "國家發展委員會", "2014", "研考會與經建會整併為國發會"),
    ("行政院經濟建設委員會", "國家發展委員會", "2014", "經建會整併為國發會"),
    ("國家通訊傳播委員會籌備處", "國家通訊傳播委員會", "2006", "NCC 正式成立"),
]


def sync_lineage_to_graph(db_path: str) -> Dict[str, int]:
    """將組織沿革 LEGACY_ORG 節點與 SUCCEEDS 邊寫入 kg_nodes / kg_edges。"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    nodes_added = 0
    edges_added = 0
    try:
        for legacy_name, current_name, year, note in LEGACY_ORG_SEED:
            legacy_id = f"LEGACY:{legacy_name}"
            conn.execute(
                "INSERT OR IGNORE INTO kg_nodes (node_id, node_type, label, attribute_json) "
                "VALUES (?, 'LEGACY_ORG', ?, ?)",
                (legacy_id, legacy_name, f'{{"retired_year": "{year}"}}'),
            )
            if conn.total_changes:
                nodes_added += 1

            # 嘗試尋找現制機關在 kg_nodes 或 ministry_mandate_profiles 中的節點 ID
            cur_row = conn.execute(
                "SELECT node_id FROM kg_nodes WHERE label = ? LIMIT 1",
                (current_name,),
            ).fetchone()
            if cur_row:
                cur_id = cur_row["node_id"]
            else:
                mp_row = conn.execute(
                    "SELECT domain_code FROM ministry_mandate_profiles WHERE agency_name = ? LIMIT 1",
                    (current_name,),
                ).fetchone()
                cur_id = mp_row["domain_code"] if mp_row else f"ORG:{current_name}"
                conn.execute(
                    "INSERT OR IGNORE INTO kg_nodes (node_id, node_type, label, attribute_json) "
                    "VALUES (?, 'ORG', ?, '{}')",
                    (cur_id, current_name),
                )

            edge_id = f"{cur_id}::SUCCEEDS::{legacy_id}"
            conn.execute(
                "INSERT OR REPLACE INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) "
                "VALUES (?, ?, 'SUCCEEDS', ?, ?, ?)",
                (edge_id, cur_id, legacy_id, f"{year}年 {note}", f'{{"year": "{year}"}}'),
            )
            edges_added += 1

        conn.commit()
        return {"nodes_processed": len(LEGACY_ORG_SEED), "edges_synced": edges_added}
    finally:
        conn.close()


def resolve_lineage(db_path: str, query: str) -> Dict[str, Any]:
    """雙向查詢組織改制沿革（支援舊機關 ➔ 現制，或現制 ➔ 歷史前身）。"""
    kw = query.strip()
    if not kw:
        return {"query": query, "matches": []}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT e.src_id, s.label AS current_name, e.dst_id, t.label AS legacy_name, e.evidence "
            "FROM kg_edges e "
            "LEFT JOIN kg_nodes s ON e.src_id = s.node_id "
            "LEFT JOIN kg_nodes t ON e.dst_id = t.node_id "
            "WHERE e.rel_type = 'SUCCEEDS' AND (s.label LIKE ? OR t.label LIKE ? OR e.src_id LIKE ? OR e.evidence LIKE ?)",
            (f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{kw}%"),
        ).fetchall()

        matches: List[Dict[str, Any]] = []
        for r in rows:
            matches.append({
                "current_id": r["src_id"],
                "current_name": r["current_name"] or r["src_id"],
                "legacy_name": r["legacy_name"] or r["dst_id"].replace("LEGACY:", ""),
                "evidence": r["evidence"],
            })
        return {"query": kw, "matches": matches}
    finally:
        conn.close()
