import sys
from pathlib import Path

# Setup path to import charter_resolver as requested
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.append(str(SCRIPTS_DIR))

import pytest
import sqlite3
import json
import charter_resolver

@pytest.fixture
def db_path(tmp_path):
    """Creates a temporary SQLite database for testing."""
    db = tmp_path / "test_charter.db"
    conn = sqlite3.connect(str(db))
    conn.execute("""
        CREATE TABLE ministry_mandate_profiles (
            domain_code TEXT PRIMARY KEY,
            prefix TEXT,
            agency_name TEXT,
            oid TEXT,
            level INTEGER,
            parent_code TEXT,
            attribute_json TEXT
        )
    """)
    conn.commit()
    conn.close()
    return str(db)

def insert_profile(db_path, domain_code, agency_name, oid, level, parent_code, attr_dict):
    """Helper to insert test data into the temporary database."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO ministry_mandate_profiles (domain_code, prefix, agency_name, oid, level, parent_code, attribute_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (domain_code, "", agency_name, oid, level, parent_code, json.dumps(attr_dict))
    )
    conn.commit()
    conn.close()

def test_parse_attr():
    """Test the JSON parsing utility."""
    assert charter_resolver._parse_attr('{"key": "value"}') == {"key": "value"}
    assert charter_resolver._parse_attr(None) == {}
    assert charter_resolver._parse_attr("invalid json") == {}

def test_has_charter():
    """Test the logic that determines if a node has charter information."""
    # Test laws
    assert charter_resolver._has_charter({"charter_laws": ["law1"]}) is True
    assert charter_resolver._has_charter({"laws": ["law1"]}) is True
    # Test mandates
    assert charter_resolver._has_charter({"core_mandates": ["m1"]}) is True
    # Test summary
    assert charter_resolver._has_charter({"mandate_summary": "some text"}) is True
    assert charter_resolver._has_charter({"core_mandate": "some text"}) is True
    # Test empty/missing
    assert charter_resolver._has_charter({}) is False
    assert charter_resolver._has_charter({"mandate_summary": "  "}) is False

def test_resolve_charter_by_oid_not_found(db_path):
    """Test behavior when the OID does not exist."""
    result = charter_resolver.resolve_charter_by_oid(db_path, "NONEXISTENT")
    assert result["status"] == "not_found"

def test_resolve_charter_by_oid_self_only(db_path):
    """Test when the target itself has the charter and no parent is involved."""
    insert_profile(db_path, "D1", "Agency 1", "O1", 2, None, {"charter_laws": ["Law A"]})
    
    result = charter_resolver.resolve_charter_by_oid(db_path, "O1")
    assert result["status"] == "resolved"
    assert len(result["resolution_path"]) == 1
    assert result["resolution_path"][0]["direction"] == "self"
    assert result["resolution_path"][0]["domain_code"] == "D1"

def test_resolve_charter_by_oid_upward_inheritance(db_path):
    """Test when the target has no charter, but its parent does."""
    # Parent (L1) has charter
    insert_profile(db_path, "P1", "Parent Agency", "OP1", 1, None, {"charter_laws": ["Parent Law"]})
    # Child (L2) has no charter
    insert_profile(db_path, "C1", "Child Agency", "OC1", 2, "P1", {})

    result = charter_resolver.resolve_charter_by_oid(db_path, "OC1")
    # Status is "resolved" because the resolution path found the parent's charter
    assert result["status"] == "resolved"
    assert len(result["resolution_path"]) == 1
    assert result["resolution_path"][0]["direction"] == "upward_inherit"
    assert result["resolution_path"][0]["domain_code"] == "P1"

def test_resolve_charter_by_oid_downward_expansion(db_path):
    """Test when a Level 1 agency has no charter but has children that do."""
    # L1 Agency (No charter)
    insert_profile(db_path, "L1_D", "L1 Agency", "L1_O", 1, None, {})
    # L2 Child (Has charter)
    insert_profile(db_path, "L2_D", "L2 Child", "L2_O", 2, "L1_D", {"charter_laws": ["Child Law"]})

    result = charter_resolver.resolve_charter_by_oid(db_path, "L1_O")
    # Status is "missing_charter" because the target itself has nothing, 
    # but children_with_charter should be populated.
    assert result["status"] == "missing_charter"
    assert len(result["children_with_charter"]) == 1
    assert result["children_with_charter"][0]["domain_code"] == "L2_D"

def test_audit_charter_gaps(db_path):
    """Test the gap audit scanning logic."""
    # 1. L1 with charter
    insert_profile(db_path, "D1", "L1 OK", "O1", 1, None, {"charter_laws": ["L1"]})
    # 2. L1 without charter
    insert_profile(db_path, "D2", "L1 MISSING", "O2", 1, None, {})
    # 3. L2 with charter
    insert_profile(db_path, "D3", "L2 OK", "O3", 2, "D1", {"charter_laws": ["L2"]})
    # 4. L2 without charter
    insert_profile(db_path, "D4", "L2 MISSING", "O4", 2, "D1", {})

    result = charter_resolver.audit_charter_gaps(db_path)
    
    assert result["total_profiles"] == 4
    assert result["with_charter"] == 2
    assert len(result["missing_l1"]) == 1
    assert result["missing_l1"][0]["domain_code"] == "D2"
    assert len(result["missing_l2"]) == 1
    assert result["missing_l2"][0]["domain_code"] == "D4"
