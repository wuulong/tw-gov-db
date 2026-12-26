import sys
import os
import pytest
import sqlite3
from unittest.mock import MagicMock

# Add scripts directory to sys.path to allow importing authority_resolver
# Using relative path from tests/ to scripts/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'scripts')))
from authority_resolver import resolve_authority

class MockRow(dict):
    """A helper class to simulate sqlite3.Row behavior for dict() conversion and access."""
    pass

@pytest.fixture
def mock_db(tmp_path):
    """Provides a dummy database path."""
    return str(tmp_path / "test.db")

def test_resolve_authority_empty_query(mock_db):
    """Test that an empty or whitespace query returns the default empty structure."""
    # Test empty string
    result_empty = resolve_authority(mock_db, "")
    assert result_empty["query"] == ""
    assert result_empty["primary_agencies"] == []
    assert result_empty["units"] == []
    assert result_empty["co_regulates"] == []
    assert result_empty["evidence"] == []

    # Test whitespace
    result_ws = resolve_authority(mock_db, "   ")
    assert result_ws["query"] == "   "
    assert result_ws["primary_agencies"] == []

def test_resolve_authority_no_results(mock_db, monkeypatch):
    """Test that a query with no matches returns empty lists."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    
    mock_conn.execute.return_value = mock_cursor
    mock_conn.row_factory = None
    def mock_connect(path):
        return mock_conn

    monkeypatch.setattr(sqlite3, "connect", mock_connect)
    mock_cursor.fetchall.return_value = []

    result = resolve_authority(mock_db, "nonexistent")
    assert result["query"] == "nonexistent"
    assert result["primary_agencies"] == []
    assert result["units"] == []
    assert result["co_regulates"] == []
    assert result["evidence"] == []

def test_resolve_authority_success(mock_db, monkeypatch):
    """Test the successful resolution flow with mocked database data."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()

    # Data for kg_nodes
    nodes_data = [
        MockRow({"node_id": "N1", "node_type": "agency", "label": "Digital Ministry"}),
        MockRow({"node_id": "N2", "node_type": "unit", "label": "Cyber Security"})
    ]
    
    # Data for kg_edges
    edges_data = [
        MockRow({
            "src_id": "N1", 
            "src_label": "Digital Ministry", 
            "rel_type": "CO_REGULATES", 
            "dst_id": "N2", 
            "dst_label": "Cyber Security", 
            "evidence": "Law A"
        })
    ]
    
    # Data for ministry_mandate_profiles
    mp_data = [
        MockRow({
            "domain_code": "D1", 
            "prefix": "P1", 
            "agency_name": "Digital Ministry", 
            "level": 1, 
            "parent_code": "", 
            "attribute_json": '{"mandate_summary": "Digital governance"}'
        }),
        MockRow({
            "domain_code": "D2", 
            "prefix": "P2", 
            "agency_name": "Cyber Unit", 
            "level": 2, 
            "parent_code": "D1", 
            "attribute_json": '{"mandate_summary": "Cyber protection"}'
        })
    ]

    def side_effect_execute(query, params=None):
        m_cursor = MagicMock()
        q = query.lower()
        if "kg_nodes" in q:
            m_cursor.fetchall.return_value = nodes_data
        elif "kg_edges" in q:
            m_cursor.fetchall.return_value = edges_data
        elif "ministry_mandate_profiles" in q:
            m_cursor.fetchall.return_value = mp_data
        else:
            m_cursor.fetchall.return_value = []
        return m_cursor

    mock_conn.execute.side_effect = side_effect_execute
    monkeypatch.setattr(sqlite3, "connect", lambda path: mock_conn)

    result = resolve_authority(mock_db, "Digital")

    assert result["query"] == "Digital"
    # Check primary agencies (Level 1)
    assert len(result["primary_agencies"]) == 1
    assert result["primary_agencies"][0]["agency_name"] == "Digital Ministry"
    assert result["primary_agencies"][0]["mandate_summary"] == "Digital governance"
    
    # Check units (Level 2)
    assert len(result["units"]) == 1
    assert result["units"][0]["unit_name"] == "Cyber Unit"
    assert result["units"][0]["parent_code"] == "D1"
    
    # Check co-regulates
    assert len(result["co_regulates"]) == 2
    assert "node_id" in result["co_regulates"][0]
    
    # Check evidence list
    assert isinstance(result["evidence"], list)

def test_resolve_authority_json_error(mock_db, monkeypatch):
    """Test that invalid JSON in attribute_json does not crash the function."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()

    nodes_data = [MockRow({"node_id": "N1", "node_type": "agency", "label": "Agency"})]
    mp_data = [
        MockRow({
            "domain_code": "D1", 
            "prefix": "P1", 
            "agency_name": "Agency", 
            "level": 1, 
            "parent_code": "", 
            "attribute_json": '{"invalid": json' # Broken JSON
        })
    ]

    def side_effect_execute(query, params=None):
        m_cursor = MagicMock()
        q = query.lower()
        if "kg_nodes" in q:
            m_cursor.fetchall.return_value = nodes_data
        elif "kg_edges" in q:
            m_cursor.fetchall.return_value = []
        elif "ministry_mandate_profiles" in q:
            m_cursor.fetchall.return_value = mp_data
        else:
            m_cursor.fetchall.return_value = []
        return m_cursor

    mock_conn.execute.side_effect = side_effect_execute
    monkeypatch.setattr(sqlite3, "connect", lambda path: mock_conn)

    # Should not raise exception
    result = resolve_authority(mock_db, "Agency")
    # mandate_summary should fall back to empty string due to try-except
    assert result["primary_agencies"][0]["mandate_summary"] == ""

def test_resolve_authority_db_error(mock_db, monkeypatch):
    """Test that database connection errors are propagated."""
    def connect_error(path):
        raise sqlite3.Error("Connection failed")

    monkeypatch.setattr(sqlite3, "connect", connect_error)

    with pytest.raises(sqlite3.Error, match="Connection failed"):
        resolve_authority(mock_db, "test")

def test_resolve_authority_limit_parameter(mock_db, monkeypatch):
    """Test that the limit parameter is correctly passed to SQL queries."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    
    mock_conn.execute.return_value = mock_cursor
    mock_conn.row_factory = None
    def mock_connect(path):
        return mock_conn

    monkeypatch.setattr(sqlite3, "connect", mock_connect)
    mock_cursor.fetchall.return_value = []

    limit_val = 5
    resolve_authority(mock_db, "test", limit=limit_val)

    # Check if execute was called with correct limit parameters
    # The code makes 3 main calls to execute()
    calls = mock_conn.execute.call_args_list
    
    # 1st call: kg_nodes (params + [limit * 2])
    args1, kwargs1 = calls[0]
    assert args1[1][-1] == limit_val * 2
    
    # 2nd call: ministry_mandate_profiles (params + [limit * 3])
    args2, kwargs2 = calls[1]
    assert args2[1][-1] == limit_val * 3
