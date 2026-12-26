#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for govdb_core.py"""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import govdb_core


def _create_master_db(db_path: Path) -> Path:
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE master_agencies (
            agency_oid TEXT PRIMARY KEY,
            org_code TEXT,
            agency_name TEXT,
            parent_oid TEXT,
            level_type TEXT,
            updated_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE agency_mandates (
            mandate_id INTEGER PRIMARY KEY,
            agency_oid TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE publisher_aliases (
            alias_id INTEGER PRIMARY KEY,
            raw_publisher_name TEXT,
            mapped_agency_oid TEXT,
            confidence_score REAL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE domain_deployments (
            domain_id TEXT PRIMARY KEY,
            domain_name TEXT,
            root_agency_oid TEXT,
            repo_path TEXT,
            deployment_status TEXT
        )
        """
    )
    cur.executemany(
        "INSERT INTO master_agencies VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("2.16.886.101.20003.20001", "A01", "行政院", None, "L1", "2026-01-01"),
            ("2.16.886.101.20003.20002", "A02", "經濟部", "2.16.886.101.20003.20001", "L2", "2026-01-02"),
            ("2.16.886.101.20003.20003", "A03", "水利署", "2.16.886.101.20003.20002", "L3", "2026-01-03"),
        ],
    )
    cur.execute("INSERT INTO agency_mandates VALUES (1, '2.16.886.101.20003.20002')")
    cur.execute(
        "INSERT INTO publisher_aliases VALUES (10, '經濟部水利署', '2.16.886.101.20003.20003', 0.95)"
    )
    cur.execute(
        "INSERT INTO domain_deployments VALUES ('GOV-A09', 'tw-moea-db', '2.16.886.101.20003.20002', 'tw-moea-db', 'ACTIVE')"
    )
    conn.commit()
    conn.close()
    return db_path


def _create_universal_keys_db(db_path: Path) -> Path:
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE zipcode_registry (
            zipcode TEXT,
            city_name TEXT,
            district_name TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE admin_codes (
            city_name TEXT,
            district_name TEXT,
            admin_code TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE corporate_registry (
            tax_id TEXT PRIMARY KEY,
            company_name TEXT,
            registered_address TEXT,
            admin_code TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE npo_registry (
            npo_id TEXT PRIMARY KEY,
            npo_name TEXT,
            npo_type TEXT,
            city_name TEXT,
            address TEXT
        )
        """
    )
    cur.execute("INSERT INTO zipcode_registry VALUES ('100', '臺北市', '中正區')")
    cur.execute("INSERT INTO admin_codes VALUES ('臺北市', '中正區', '63000050')")
    cur.execute("INSERT INTO corporate_registry VALUES ('12345678', '測試股份有限公司', '臺北市中正區', '63000050')")
    cur.execute("INSERT INTO npo_registry VALUES ('87654321', '測試基金會', '財團法人', '臺北市', '中正區')")
    conn.commit()
    conn.close()
    return db_path


def test_get_db_connection_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        govdb_core.get_db_connection(tmp_path / "missing.db")


def test_get_db_connection_returns_row_factory(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    conn = govdb_core.get_db_connection(db_path)
    try:
        row = conn.execute("SELECT agency_name FROM master_agencies WHERE org_code = 'A01'").fetchone()
        assert row["agency_name"] == "行政院"
    finally:
        conn.close()


def test_search_agencies(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    res = govdb_core.search_agencies(" 經濟 ", limit=10, db_path=db_path)
    assert len(res) == 1
    assert res[0]["org_code"] == "A02"

    by_code = govdb_core.search_agencies("A03", limit=5, db_path=db_path)
    assert len(by_code) == 1
    assert by_code[0]["agency_name"] == "水利署"


def test_get_agency_tree_with_parent_and_children(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    tree = govdb_core.get_agency_tree("經濟部", db_path=db_path)
    assert tree["org_code"] == "A02"
    assert tree["parent"]["agency_name"] == "行政院"
    assert len(tree["children"]) == 1
    assert tree["children"][0]["agency_name"] == "水利署"


def test_get_agency_tree_root_and_not_found(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    root = govdb_core.get_agency_tree("行政院", db_path=db_path)
    assert root["parent"] is None
    assert len(root["children"]) == 1

    with pytest.raises(ValueError, match="找不到指定機關"):
        govdb_core.get_agency_tree("不存在機關", db_path=db_path)


def test_search_publisher_alias(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    res = govdb_core.search_publisher_alias("水利署", db_path=db_path)
    assert len(res) == 1
    assert res[0]["agency_name"] == "水利署"
    assert res[0]["confidence_score"] == pytest.approx(0.95)


def test_get_domain_deployments(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    res = govdb_core.get_domain_deployments(db_path=db_path)
    assert len(res) == 1
    assert res[0]["domain_id"] == "GOV-A09"
    assert res[0]["root_agency_name"] == "經濟部"


def test_get_db_stats_full_and_partial(tmp_path):
    db_path = _create_master_db(tmp_path / "gov_master.db")
    stats = govdb_core.get_db_stats(db_path=db_path)
    assert stats["master_agencies"] == 3
    assert stats["agency_mandates"] == 1
    assert stats["publisher_aliases"] == 1
    assert stats["domain_deployments"] == 1
    assert stats["agencies_with_parent"] == 2

    # Missing optional tables should default to 0
    partial_db = tmp_path / "partial.db"
    conn = sqlite3.connect(str(partial_db))
    conn.execute("CREATE TABLE master_agencies (agency_oid TEXT, parent_oid TEXT)")
    conn.execute("INSERT INTO master_agencies VALUES ('1', NULL)")
    conn.commit()
    conn.close()
    pstats = govdb_core.get_db_stats(db_path=partial_db)
    assert pstats["master_agencies"] == 1
    assert pstats["agency_mandates"] == 0
    assert pstats["agencies_with_parent"] == 0


def test_get_db_status(tmp_path):
    _create_master_db(tmp_path / "master_agencies.sqlite")
    res = govdb_core.get_db_status(db_dir=tmp_path)
    assert res["master_agencies.sqlite"]["status"] == "OK"
    assert any(obj["name"] == "master_agencies" and obj["count"] == 3 for obj in res["master_agencies.sqlite"]["objects"])
    assert res["universal_keys.sqlite"]["status"] == "NOT_FOUND"


def test_search_zipcode(tmp_path):
    assert govdb_core.search_zipcode("中正區", db_dir=tmp_path) == []
    _create_universal_keys_db(tmp_path / "universal_keys.sqlite")
    rows = govdb_core.search_zipcode("中正", db_dir=tmp_path)
    assert len(rows) == 1
    assert rows[0]["zipcode"] == "100"
    assert rows[0]["admin_code"] == "63000050"


def test_resolve_tax_id_corporate_and_npo(tmp_path, monkeypatch):
    _create_universal_keys_db(tmp_path / "universal_keys.sqlite")
    monkeypatch.setattr(govdb_core, "DB_PATH", tmp_path / "gov_master.db")
    orig_exists = Path.exists

    def fake_exists(self):
        if self.name == "domain_map_config.json":
            return False
        return orig_exists(self)

    monkeypatch.setattr(Path, "exists", fake_exists)

    corp = govdb_core.resolve_tax_id(" 12345678 ")
    assert corp["tax_id"] == "12345678"
    assert corp["gov_300"]["found"] is True
    assert corp["gov_300"]["table"] == "corporate_registry"
    assert corp["gov_300"]["company_name"] == "測試股份有限公司"
    assert "GOV-A09" in corp["domains"]

    npo = govdb_core.resolve_tax_id("87654321")
    assert npo["gov_300"]["found"] is True
    assert npo["gov_300"]["table"] == "npo_registry"
    assert npo["gov_300"]["npo_name"] == "測試基金會"

    missing = govdb_core.resolve_tax_id("00000000")
    assert missing["gov_300"]["found"] is False
