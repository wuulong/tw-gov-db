"""一鍵同步遠端 law_db 既有法規關聯 (law_relationships + law_hierarchy_relationships) 至 local_gov_org.db."""

import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJECT_ROOT / "events-2026Q3" / "law_meta_in" / "scripts"))
from law_engine.core import get_db_connection  # noqa: E402

ORG_DB = Path(__file__).resolve().parents[1] / "data" / "local_gov_org.db"
GENERIC_SKIP = ("其他有關法律", "其他法律", "有關法令", "相關法規")


def sync_from_law_db() -> dict:
    pg = get_db_connection()
    pg_cur = pg.cursor()
    sq = sqlite3.connect(str(ORG_DB))

    rel_count = 0
    hier_count = 0
    skipped = 0

    try:
        # 1. law_relationships -> REFERENCES
        pg_cur.execute(
            "SELECT main_law_name, related_law_name, relationship_type, data FROM law_relationships"
        )
        for r in pg_cur.fetchall():
            src = (r.get("main_law_name") or "").strip()
            dst = (r.get("related_law_name") or "").strip()
            if not src or not dst or any(g in dst for g in GENERIC_SKIP):
                skipped += 1
                continue
            data = r.get("data") or {}
            ev = data.get("關聯說明") or r.get("relationship_type") or "law_db:law_relationships"
            src_id = f"LAW:{src}"
            dst_id = f"LAW:{dst}"
            sq.execute(
                "INSERT OR IGNORE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'LAW', ?, '{}')",
                (src_id, src),
            )
            sq.execute(
                "INSERT OR IGNORE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'LAW', ?, '{}')",
                (dst_id, dst),
            )
            sq.execute(
                "INSERT OR REPLACE INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) "
                "VALUES (?, ?, 'REFERENCES', ?, ?, '{}')",
                (f"{src_id}::REFERENCES::{dst_id}", src_id, dst_id, str(ev)[:120]),
            )
            rel_count += 1

        # 2. law_hierarchy_relationships -> DELEGATES (若欄位存在)
        try:
            pg_cur.execute("SELECT * FROM law_hierarchy_relationships LIMIT 1")
            sample = pg_cur.fetchone()
            if sample:
                cols = list(sample.keys())
                p_col = next((c for c in ("parent_law_name", "main_law_name", "parent_name") if c in cols), None)
                c_col = next((c for c in ("child_law_name", "sub_law_name", "child_name") if c in cols), None)
                if p_col and c_col:
                    pg_cur.execute(f"SELECT {p_col}, {c_col} FROM law_hierarchy_relationships")
                    for r in pg_cur.fetchall():
                        src = (r.get(p_col) or "").strip()
                        dst = (r.get(c_col) or "").strip()
                        if not src or not dst:
                            continue
                        src_id = f"LAW:{src}"
                        dst_id = f"LAW:{dst}"
                        sq.execute(
                            "INSERT OR IGNORE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'LAW', ?, '{}')",
                            (src_id, src),
                        )
                        sq.execute(
                            "INSERT OR IGNORE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'LAW', ?, '{}')",
                            (dst_id, dst),
                        )
                        sq.execute(
                            "INSERT OR REPLACE INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) "
                            "VALUES (?, ?, 'DELEGATES', ?, 'law_db:law_hierarchy_relationships', '{}')",
                            (f"{src_id}::DELEGATES::{dst_id}", src_id, dst_id),
                        )
                        hier_count += 1
        except Exception:
            pass

        sq.commit()
        return {"references_synced": rel_count, "delegates_synced": hier_count, "skipped_generic": skipped}
    finally:
        pg.close()
        sq.close()


if __name__ == "__main__":
    import json
    print(json.dumps(sync_from_law_db(), ensure_ascii=False, indent=2))
