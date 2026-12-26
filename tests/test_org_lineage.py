import sys
import os
import sqlite3
import pytest

# Add scripts directory to sys.path using relative path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../scripts')))

import org_lineage

@pytest.fixture
def db_setup(tmp_path):
    """Fixture to create a temporary database with the required schema."""
    db_file = tmp_path / "test_kg.db"
    db_path = str(db_file)
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create tables
    cursor.execute("""
        CREATE TABLE kg_nodes (
            node_id TEXT PRIMARY KEY,
            node_type TEXT,
            label TEXT,
            attribute_json TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE kg_edges (
            edge_id TEXT PRIMARY KEY,
            src_id TEXT,
            rel_type TEXT,
            dst_id TEXT,
            evidence TEXT,
            attribute_json TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE ministry_mandate_profiles (
            agency_name TEXT,
            domain_code TEXT
        )
    """)
    
    conn.commit()
    conn.close()
    return db_path

def test_sync_lineage_to_graph_new_data(db_setup):
    """Test syncing lineage when the database is empty."""
    db_path = db_setup
    
    result = org_lineage.sync_lineage_to_graph(db_path)
    
    # The function returns the count of processed items from LEGACY_ORG_SEED
    assert result["nodes_processed"] == len(org_lineage.LEGACY_ORG_SEED)
    assert result["edges_synced"] > 0
    
    # Verify data in DB
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Check if the first legacy node from the seed exists
    first_legacy_name = org_lineage.LEGACY_ORG_SEED[0][0]
    node = cursor.execute("SELECT * FROM kg_nodes WHERE label = ?", (first_legacy_name,)).fetchone()
    assert node is not None
    assert node["node_type"] == "LEGACY_ORG"
    
    # Check if an edge exists
    edge = cursor.execute("SELECT * FROM kg_edges WHERE rel_type = 'SUCCEEDS'").fetchone()
    assert edge is not None
    
    conn.close()

def test_sync_lineage_to_graph_existing_node_in_kg_nodes(db_setup):
    """Test syncing lineage when the current agency already exists in kg_nodes."""
    db_path = db_setup
    
    # Pick a name from the seed to ensure we hit the logic
    target_legacy = "行政院農業委員會"
    target_current = "農業部"
    target_id = "EXISTING_ID"
    
    # Pre-populate kg_nodes with the current agency
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, ?, ?, ?)",
                 (target_id, "ORG", target_current, "{}"))
    conn.commit()
    conn.close()
    
    # Run sync
    org_lineage.sync_lineage_to_graph(db_path)
    
    # Verify it used the existing ID for the edge
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    # The edge is created as: cur_id::SUCCEEDS::legacy_id
    edge = cursor.execute("SELECT src_id FROM kg_edges WHERE dst_id = ?", (f"LEGACY:{target_legacy}",)).fetchone()
    assert edge is not None
    assert edge[0] == target_id
    conn.close()

def test_sync_lineage_to_graph_existing_node_in_profiles(db_setup):
    """Test syncing lineage when the current agency exists in ministry_mandate_profiles."""
    db_path = db_setup
    
    # Pick a name from the seed
    target_legacy = "行政院農業委員會"
    target_current = "農業部"
    target_profile_id = "PROFILE_ID"
    
    # Pre-populate profiles
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO ministry_mandate_profiles (agency_name, domain_code) VALUES (?, ?)",
                 (target_current, target_profile_id))
    conn.commit()
    conn.close()
    
    # Run sync
    org_lineage.sync_lineage_to_graph(db_path)
    
    # Verify it used the profile ID for the edge
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    edge = cursor.execute("SELECT src_id FROM kg_edges WHERE dst_id = ?", (f"LEGACY:{target_legacy}",)).fetchone()
    assert edge is not None
    assert edge[0] == target_profile_id
    conn.close()

def test_resolve_lineage_success(db_setup):
    """Test resolve_lineage with valid queries."""
    db_path = db_setup
    
    # Setup data
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, ?, ?, ?)",
                 ("ORG:A", "ORG", "現制機關A", "{}"))
    conn.execute("INSERT INTO kg_nodes (node_id, node_type, label, attribute_json) VALUES (?, ?, ?, ?)",
                 ("LEGACY:B", "LEGACY_ORG", "舊機關B", '{"retired_year": "2020"}'))
    conn.execute("INSERT INTO kg_edges (edge_id, src_id, rel_type, dst_id, evidence, attribute_json) VALUES (?, ?, ?, ?, ?, ?)",
                 ("E1", "ORG:A", "SUCCEEDS", "LEGACY:B", "2020年改制", "{}"))
    conn.commit()
    conn.close()
    
    # Test current name match
    res1 = org_lineage.resolve_lineage(db_path, "現制機關A")
    assert len(res1["matches"]) == 1
    assert res1["matches"][0]["current_name"] == "現制機關A"
    assert res1["matches"][0]["legacy_name"] == "舊機關B"
    
    # Test legacy name match
    res2 = org_lineage.resolve_lineage(db_path, "舊機關B")
    assert len(res2["matches"]) == 1
    assert res2["matches"][0]["legacy_name"] == "舊機關B"
    
    # Test evidence match
    res3 = org_lineage.resolve_lineage(db_path, "2020年")
    assert len(res3["matches"]) == 1

def test_resolve_lineage_no_match(db_setup):
    """Test resolve_lineage when no matches are found."""
    db_path = db_setup
    res = org_lineage.resolve_lineage(db_path, "不存在的機關")
    assert len(res["matches"]) == 0

def test_resolve_lineage_empty_query(db_setup):
    """Test resolve_lineage with an empty query."""
    db_path = db_setup
    res = org_lineage.resolve_lineage(db_path, "   ")
    assert res["matches"] == []

def test_sync_lineage_to_graph_db_error(db_setup):
    """Test sync_lineage_to_graph when a database error occurs (e.g. missing table)."""
    db_path = db_setup
    
    # Drop a table to cause an error
    conn = sqlite3.connect(db_path)
    conn.execute("DROP TABLE kg_nodes")
    conn.commit()
    conn.close()
    
    with pytest.raises(sqlite3.OperationalError):
        org_lineage.sync_lineage_to_graph(db_path)
