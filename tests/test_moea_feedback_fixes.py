# -*- coding: utf-8 -*-
"""驗證 tw-moea-db (GOV-A09) 回饋修正項目。"""

import json
import logging
import sqlite3
import subprocess
import sys
from pathlib import Path

TW_GOV_ROOT = Path(__file__).resolve().parents[1]
if str(TW_GOV_ROOT) not in sys.path:
    sys.path.insert(0, str(TW_GOV_ROOT))

from src.core import (  # noqa: E402
    DomainRegistryResolver,
    safe_fts5_search,
    tokenize_cjk_bigrams,
)


def test_domain_registry_resolver_import():
    assert DomainRegistryResolver is not None


def test_tokenize_cjk_bigrams():
    assert tokenize_cjk_bigrams("旅博科技") == "旅博 博科 科技"
    assert tokenize_cjk_bigrams("ABC 123") == "ABC 123"


def test_safe_fts5_search_fallback_with_warning(caplog):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("CREATE VIRTUAL TABLE items_fts USING fts5(name, content='items', content_rowid='id')")
    conn.execute("INSERT INTO items (id, name) VALUES (1, '台北旅博科技股份有限公司')")
    conn.execute("INSERT INTO items_fts (rowid, name) VALUES (1, '台北旅博科技股份有限公司')")

    with caplog.at_level(logging.WARNING):
        rows = safe_fts5_search(
            conn,
            "items_fts",
            "items",
            ["name"],
            "旅博",
        )

    assert len(rows) == 1
    assert rows[0]["id"] == 1
    assert any("LIKE" in rec.message for rec in caplog.records)
    conn.close()


def test_govdb_cli_resolve_tax_id():
    import os
    cli_path = TW_GOV_ROOT / "scripts" / "govdb_cli.py"
    env = os.environ.copy()
    env["GOV_DB_DIR"] = str(TW_GOV_ROOT / "data")
    proc = subprocess.run(
        [sys.executable, str(cli_path), "resolve-tax-id", "12345678", "-j"],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    data = json.loads(proc.stdout)
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["tax_id"] == "12345678"
    assert "gov_300" in data[0]
    assert "domains" in data[0]
