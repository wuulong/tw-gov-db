import sys
from pathlib import Path
import pytest
import csv
import json
import io
from unittest.mock import patch, MagicMock

# Add the scripts directory to sys.path to allow importing gov_org_tree directly
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / 'scripts'
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.append(str(SCRIPTS_DIR))

import gov_org_tree

def test_load_oid_records(tmp_path):
    """Test that CSV records are correctly parsed into a dictionary."""
    csv_file = tmp_path / "test_oid.csv"
    # Using utf-8-sig as the script expects it
    content = (
        "OID,機關名稱,機關代號,電話,地址,DN\n"
        "1.1,Org A,001,123,Addr A,DN A\n"
        "1.1.1,Org B,002,456,Addr B,DN B\n"
    )
    csv_file.write_text(content, encoding="utf-8-sig")
    
    records = gov_org_tree.load_oid_records(csv_file)
    
    assert len(records) == 2
    assert records["1.1"]["name"] == "Org A"
    assert records["1.1"]["org_code"] == "001"
    assert records["1.1.1"]["name"] == "Org B"
    assert records["1.1.1"]["org_code"] == "002"

def test_build_children_map():
    """Test the hierarchical mapping of OIDs."""
    records = {
        "1": {"name": "Root"},
        "1.1": {"name": "Child"},
        "1.1.1": {"name": "Grandchild"},
        "2": {"name": "Other"}
    }
    children = gov_org_tree.build_children_map(records)
    
    assert "1.1" in children["1"]
    assert "1.1.1" in children["1.1"]
    assert "1.1.1" not in children
    assert "2" not in children

def test_resolve_target_oid():
    """Test finding OID by exact match, name match, or partial name match."""
    records = {
        "1.1": {"name": "Ministry of A"},
        "1.2": {"name": "Department of B"},
        "2.1": {"name": "Agency C"}
    }
    
    # Exact OID match
    assert gov_org_tree.resolve_target_oid("1.1", records) == "1.1"
    # Exact Name match
    assert gov_org_tree.resolve_target_oid("Ministry of A", records) == "1.1"
    # Partial Name match
    assert gov_org_tree.resolve_target_oid("Ministry", records) == "1.1"
    # No match
    assert gov_org_tree.resolve_target_oid("Unknown", records) is None

def test_flatten_subtree():
    """Test flattening a subtree into a list with an optional limit."""
    records = {
        "1": {"name": "1"},
        "1.1": {"name": "1.1"},
        "1.1.1": {"name": "1.1.1"},
        "1.2": {"name": "1.2"},
        "2": {"name": "2"}
    }
    children = {
        "1": ["1.1", "1.2"],
        "1.1": ["1.1.1"]
    }
    
    # Test full subtree
    flat = gov_org_tree.flatten_subtree("1", records, children)
    assert len(flat) == 4
    assert [r["name"] for r in flat] == ["1", "1.1", "1.1.1", "1.2"]
    
    # Test with limit
    flat_limited = gov_org_tree.flatten_subtree("1", records, children, limit=2)
    assert len(flat_limited) == 2
    assert [r["name"] for r in flat_limited] == ["1", "1.1"]

def test_build_json_tree():
    """Test the recursive JSON tree construction."""
    records = {
        "1": {"name": "1", "oid": "1"},
        "1.1": {"name": "1.1", "oid": "1.1"}
    }
    children = {"1": ["1.1"]}
    tree = gov_org_tree.build_json_tree("1", records, children)
    
    assert tree["name"] == "1"
    assert len(tree["children"]) == 1
    assert tree["children"][0]["name"] == "1.1"
    assert tree["children"][0]["children"] == []

def test_render_text_tree():
    """Test the text-based tree rendering."""
    records = {
        "1": {"name": "Root"},
        "1.1": {"name": "Child"},
        "1.1.1": {"name": "Grandchild"}
    }
    children = {
        "1": ["1.1"],
        "1.1": ["1.1.1"]
    }
    
    # Test top-level tree (root_oid="1")
    text = gov_org_tree.render_text_tree(records, children, root_oid="1")
    assert "Root" in text
    assert "|-- Child" in text
    assert "|   |-- Grandchild" in text

    # Test specific OID tree
    text_oid = gov_org_tree.render_text_tree(records, children, root_oid="1.1")
    assert "-- Child (1.1)" in text_oid
    assert "|-- Grandchild" in text_oid

def test_main_version(monkeypatch):
    """Test the CLI 'version' command."""
    monkeypatch.setattr(sys, "argv", ["gov_org_tree.py", "version"])
    with patch("sys.stdout", new=io.StringIO()) as fake_out:
        gov_org_tree.main()
        output = fake_out.getvalue().strip()
        assert "gov_org_tree.py v1.0.0" in output

def test_main_schema(monkeypatch):
    """Test the CLI 'schema' command."""
    monkeypatch.setattr(sys, "argv", ["gov_org_tree.py", "schema"])
    with patch("sys.stdout", new=io.StringIO()) as fake_out:
        gov_org_tree.main()
        output = json.loads(fake_out.getvalue().strip())
        assert "fields" in output
        assert "oid" in output["fields"]

def test_main_tree_command(monkeypatch, tmp_path):
    """Test the CLI 'tree' command using mocks to avoid file system access."""
    # Mock arguments: tree command for OID 1.1
    monkeypatch.setattr(sys, "argv", ["gov_org_tree.py", "tree", "1.1"])
    
    # Mock find_default_csv to return an existing dummy path
    dummy_csv = tmp_path / "dummy.csv"
    dummy_csv.touch()
    monkeypatch.setattr(gov_org_tree, "find_default_csv", lambda: dummy_csv)
    
    # Mock load_oid_records to return dummy data
    records = {"1.1": {"name": "Org A", "oid": "1.1"}}
    monkeypatch.setattr(gov_org_tree, "load_oid_records", lambda x: records)
    
    # Mock build_children_map to return empty
    monkeypatch.setattr(gov_org_tree, "build_children_map", lambda x: {})

    with patch("sys.stdout", new=io.StringIO()) as fake_out:
        gov_org_tree.main()
        output = fake_out.getvalue().strip()
        assert "Org A" in output
