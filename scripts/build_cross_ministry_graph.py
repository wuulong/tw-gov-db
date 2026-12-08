"""
[metadata]
name: build_cross_ministry_graph
cgs_version: 2.6
spec: docs/specs/SPEC_cross_ministry_graph.md
manual: docs/manuals/build_cross_ministry_graph.md
description: 建構跨部會知識圖譜 (kg_nodes / kg_edges)，實作 CO_REGULATES 共管網與 TRIGGERS 因果鏈。
"""
import argparse
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

__cli_spec_version__ = "2.6"

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "local_gov_org.db"

TOPICS = ["能源", "化學", "金融", "食品", "運輸", "觀光", "醫療", "廢棄物", "水資源", "建築"]

# 核心法定與實務跨部會因果鏈 (具 PCode 證據)
SEED_TRIGGERS = [
    ("GOV-A19", "GOV-A21", "漁業法第52條(M0050001): 主管機關應會同有關機關洽由金融機構辦理漁業貸款"),
    ("GOV-A13", "GOV-A20", "環境影響評估法(O0090001): 土地開發變更須先經環評審查許可"),
    ("GOV-A20", "GOV-A09", "工廠管理輔導法(J0030042): 設廠登記前須符合環保排放與環評規定"),
    ("GOV-A20", "GOV-A21", "綠色金融行動方案: 高碳排與環保裁罰紀錄影響金融授信與ESG評等"),
    ("GOV-A19", "GOV-A18", "食品安全衛生管理法(L0040001): 農產初級源頭檢疫銜接市售食品衛生查驗"),
]


def build_graph(db_path: Path = DB_PATH) -> dict:
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kg_nodes (
            node_id TEXT PRIMARY KEY,
            node_type TEXT NOT NULL,
            label TEXT NOT NULL,
            attribute_json TEXT DEFAULT '{}'
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kg_edges (
            edge_id TEXT PRIMARY KEY,
            src_id TEXT NOT NULL,
            rel_type TEXT NOT NULL,
            dst_id TEXT NOT NULL,
            evidence TEXT DEFAULT '',
            attribute_json TEXT DEFAULT '{}'
        )
    """)

    # 1. 寫入 ORG 節點 (Level 1 部會 + Level 2 子單位)
    l1_rows = conn.execute("SELECT domain_code, agency_name FROM ministry_mandate_profiles WHERE level=1").fetchall()
    for dcode, name in l1_rows:
        conn.execute(
            "INSERT OR REPLACE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'ORG', ?, '{}')",
            (dcode, name),
        )

    # 2. 自動計算 CO_REGULATES 共管網 (部會 + 具體 Level 2 子單位)
    l2_rows = conn.execute("SELECT domain_code, parent_code, agency_name, attribute_json FROM ministry_mandate_profiles WHERE level=2").fetchall()
    topic_orgs = defaultdict(set)
    topic_l2_units = defaultdict(set)
    for dcode_l2, pcode, name, attr in l2_rows:
        conn.execute(
            "INSERT OR REPLACE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'ORG_L2', ?, '{}')",
            (dcode_l2, name),
        )
        inds_list = json.loads(attr).get("jurisdiction_industries", [])
        inds_str = " ".join(inds_list)
        for t in TOPICS:
            if t in inds_str and pcode:
                topic_orgs[t].add(pcode)
                topic_l2_units[t].add(name)
        for ind in inds_list:
            noise_tokens = ("範例", "...", "…", "無", "N/A", "待補充")
            if 2 <= len(ind) <= 12 and pcode and not any(nt in ind for nt in noise_tokens):
                topic_orgs[ind].add(pcode)
                topic_l2_units[ind].add(name)

    co_edges = 0
    for t, pcodes in topic_orgs.items():
        if len(pcodes) < 2:
            continue
        tid = f"TOPIC:{t}"
        conn.execute("INSERT OR REPLACE INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, 'TOPIC', ?, '{}')", (tid, t))
        for pcode in sorted(pcodes):
            eid = f"{tid}--CO_REGULATES-->{pcode}"
            conn.execute(
                "INSERT OR REPLACE INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) VALUES (?, ?, 'CO_REGULATES', ?, '部會級共管交集', '{}')",
                (eid, tid, pcode),
            )
            co_edges += 1
        for uname in sorted(topic_l2_units[t]):
            eid_u = f"{tid}--CO_REGULATES_UNIT-->{uname}"
            conn.execute(
                "INSERT OR REPLACE INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) VALUES (?, ?, 'CO_REGULATES_UNIT', ?, 'Level 2 子單位共管', '{}')",
                (eid_u, tid, uname),
            )
            co_edges += 1

    # 3. 寫入 TRIGGERS 因果鏈
    trig_edges = 0
    for src, dst, ev in SEED_TRIGGERS:
        eid = f"{src}--TRIGGERS-->{dst}"
        conn.execute(
            "INSERT OR REPLACE INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) VALUES (?, ?, 'TRIGGERS', ?, ?, '{}')",
            (eid, src, dst, ev),
        )
        trig_edges += 1

    conn.commit()
    total_nodes = conn.execute("SELECT COUNT(*) FROM kg_nodes").fetchone()[0]
    total_edges = conn.execute("SELECT COUNT(*) FROM kg_edges").fetchone()[0]
    conn.close()
    return {"nodes": total_nodes, "edges": total_edges, "co_regulates_edges": co_edges, "triggers_edges": trig_edges}


def main():
    parser = argparse.ArgumentParser(description="建構跨部會知識圖譜 (CO_REGULATES + TRIGGERS)")
    parser.add_argument("-j", "--json", action="store_true", help="JSON 輸出")
    args = parser.parse_args()
    res = build_graph()
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(res)


if __name__ == "__main__":
    main()
