import sys
from pathlib import Path

# Setup path to import blast_radius directly
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.append(str(SCRIPTS_DIR))

import blast_radius
import sqlite3
import pytest

@pytest.fixture
def mock_db(tmp_path):
    """Creates a temporary SQLite database with the required schema."""
    db_file = tmp_path / "test_kg.db"
    conn = sqlite3.connect(str(db_file))
    cursor = conn.cursor()
    # Create tables
    cursor.execute("CREATE TABLE kg_nodes (node_id TEXT, node_type TEXT, label TEXT)")
    cursor.execute("CREATE TABLE kg_edges (src_id TEXT, rel_type TEXT, dst_id TEXT, evidence TEXT)")
    conn.commit()
    conn.close()
    return str(db_file)

def test_empty_query(mock_db):
    """Test that an empty query returns the expected empty structure."""
    result = blast_radius.compute_blast_radius(mock_db, "")
    assert result["query"] == ""
    assert result["seed_nodes"] == []
    assert result["impacted_nodes"] == []
    assert result["impact_paths"] == []

def test_no_seeds_found(mock_db):
    """Test that a query with no matches returns empty lists."""
    result = blast_radius.compute_blast_radius(mock_db, "NonExistentLaw")
    assert result["seed_nodes"] == []
    assert result["impacted_nodes"] == []

def test_successful_bfs_traversal(mock_db):
    """Test the BFS logic and depth control using a mock graph."""
    # Setup: N1 (Law) -> N2 (Dept) -> N3 (Unit)
    conn = sqlite3.connect(mock_db)
    cursor = conn.cursor()
    
    # Insert Nodes
    cursor.execute("INSERT INTO kg_nodes VALUES ('N1', 'LAW', 'Law A')")
    cursor.execute("INSERT INTO kg_nodes VALUES ('N2', 'DEPT', 'Dept B')")
    cursor.execute("INSERT INTO kg_nodes VALUES ('N3', 'UNIT', 'Unit C')")
    
    # Insert Edges
    cursor.execute("INSERT INTO kg_edges VALUES ('N1', 'affects', 'N2', 'evidence_1')")
    cursor.execute("INSERT INTO kg_edges VALUES ('N2', 'contains', 'N3', 'evidence_2')")
    
    conn.commit()
    conn.close()

    # 1. Test depth 1: Should only find N2
    result_d1 = blast_radius.compute_blast_radius(mock_db, "Law A", max_depth=1)
    assert len(result_d1["seed_nodes"]) == 1
    assert result_d1["seed_nodes"][0]["node_id"] == "N1"
    assert len(result_d1["impacted_nodes"]) == 1
    assert result_d1["impacted_nodes"][0]["node_id"] == "N2"
    assert len(result_d1["impact_paths"]) == 1

    # 2. Test depth 2: Should find N2 and N3
    result_d2 = blast_radius.compute_blast_radius(mock_db, "Law A", max_depth=2)
    assert len(result_d2["impacted_nodes"]) == 2
    impacted_ids = [n["node_id"] for n in result_d2["impacted_nodes"]]
    assert "N2" in impacted_ids
    assert "N3" in impacted_ids
    assert len(result_d2["impact_paths"]) == 2

def test_bfs_avoids_cycles(mock_db):
    """Test that the BFS handles cycles without infinite looping."""
    conn = sqlite3.connect(mock_db)
    cursor = conn.cursor()
    
    # Create a cycle: N1 -> N2 -> N1
    cursor.execute("INSERT INTO kg_nodes VALUES ('N1', 'LAW', 'Law A')")
    cursor.execute("INSERT INTO kg_nodes VALUES ('N2', 'DEPT', 'Dept B')")
    cursor.execute("INSERT INTO kg_edges VALUES ('N1', 'rel', 'N2', 'ev1')")
    cursor.execute("INSERT INTO kg_edges VALUES ('N2', 'rel', 'N1', 'ev2')")
    
    conn.commit()
    conn.close()

    result = blast_radius.compute_blast_radius(mock_db, "Law A", max_depth=5)
    # Should only visit N2 once
    assert len(result["impacted_nodes"]) == 1
    assert result["impacted_nodes"][0]["node_id"] == "N2"
