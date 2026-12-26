import sys
import os
import sqlite3
import pytest
import json
from unittest.mock import patch

# 使用 submodule 相對路徑將 scripts 目錄加入 sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../scripts')))

from jurisdiction_auditor import audit_jurisdiction

@pytest.fixture
def mock_db(tmp_path):
    """建立一個暫時性的 SQLite 資料庫並初始化結構。"""
    db_file = tmp_path / "test_audit.db"
    conn = sqlite3.connect(str(db_file))
    cursor = conn.cursor()
    
    # 建立必要的資料表
    cursor.execute("CREATE TABLE kg_nodes (node_id TEXT PRIMARY KEY, label TEXT)")
    cursor.execute("CREATE TABLE kg_edges (src_id TEXT, rel_type TEXT, dst_id TEXT)")
    cursor.execute("""
        CREATE TABLE ministry_mandate_profiles (
            domain_code TEXT, 
            agency_name TEXT, 
            level INTEGER, 
            parent_code TEXT, 
            attribute_json TEXT
        )
    """)
    
    conn.commit()
    yield str(db_file)
    conn.close()

def test_audit_jurisdiction_happy_path(mock_db):
    """測試正常流程：包含權責重疊、L1 缺口與 L2 孤立節點。"""
    conn = sqlite3.connect(mock_db)
    cursor = conn.cursor()
    
    # 1. 設定權責重疊 (Overlap)
    # Topic 1 有兩個共管單位
    cursor.execute("INSERT INTO kg_nodes VALUES ('T1', 'Topic 1'), ('A1', 'Agency 1'), ('A2', 'Agency 2')")
    cursor.execute("INSERT INTO kg_edges VALUES ('T1', 'CO_REGULATES', 'A1'), ('T1', 'CO_REGULATES', 'A2')")
    
    # 2. 設定 L1 缺口 (L1 without L2)
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('L1_GAP', 'L1 Gap Agency', 1, NULL, NULL)")
    
    # 3. 設定 L2 孤立單位 (Isolated L2)
    # 沒有產業標籤也沒有核心職掌
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('L2_ISO', 'L2 Isolated Agency', 2, 'L1_PARENT', '{}')")
    
    # 4. 設定正常的 L2 單位 (不應被列為孤立)
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('L1_PARENT', 'L1 Parent', 1, NULL, NULL)")
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('L2_NORM', 'L2 Normal Agency', 2, 'L1_PARENT', '{\"jurisdiction_industries\": [\"tech\"]}'), ('L2_NORM_M', 'L2 Normal Mandate', 2, 'L1_PARENT', '{\"core_mandates\": [\"rule\"]}')")
    # 修正：上面的 SQL 寫法在單一 execute 中插入多筆可能不符合某些 sqlite 版本，改用兩次
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('L2_NORM', 'L2 Normal Agency', 2, 'L1_PARENT', '{\"jurisdiction_industries\": [\"tech\"]}')")
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('L2_NORM_M', 'L2 Normal Mandate', 2, 'L1_PARENT', '{\"core_mandates\": [\"rule\"]}')")

    conn.commit()
    conn.close()

    result = audit_jurisdiction(mock_db)

    # 驗證 Summary
    assert result["summary"]["overlap_topics_count"] == 1
    assert result["summary"]["l1_without_l2_count"] == 1
    assert result["summary"]["isolated_l2_units_count"] == 1
    
    # 驗證 Overlaps 內容
    assert result["overlaps"][0]["topic"] == "Topic 1"
    assert len(result["overlaps"][0]["agencies"]) == 2
    
    # 驗證 Gaps 內容
    assert result["gaps"]["l1_without_l2"][0]["domain_code"] == "L1_GAP"
    assert result["gaps"]["isolated_l2_units"][0]["agency_name"] == "L2 Isolated Agency"

def test_audit_jurisdiction_staff_exclusion(mock_db):
    """測試排除幕僚單位 (Staff units) 的邏輯。"""
    conn = sqlite3.connect(mock_db)
    cursor = conn.cursor()
    
    # L1 Parent
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('P1', 'Parent', 1, NULL, NULL)")
    
    # L2 幕僚單位 (包含關鍵字 "人事")，即使沒有職掌也不應被列為孤立
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('S1', '人事部', 2, 'P1', '{}')")
    
    # L2 真正的孤立單位
    cursor.execute("INSERT INTO ministry_mandate_profiles VALUES ('I1', 'Isolated Agency', 2, 'P1', '{}')")
    
    conn.commit()
    conn.close()

    result = audit_jurisdiction(mock_db)
    
    # 孤立單位數量應為 1 (只有 Isolated Agency)
    assert result["summary"]["isolated_l2_units_count"] == 1
    assert result["gaps"]["isolated_l2_units"][0]["agency_name"] == "Isolated Agency"

def test_audit_jurisdiction_empty_db(mock_db):
    """測試空資料庫的情況。"""
    result = audit_jurisdiction(mock_db)
    
    assert result["summary"]["overlap_topics_count"] == 0
    assert result["summary"]["l1_without_l2_count"] == 0
    assert result["summary"]["isolated_l2_units_count"] == 0

def test_audit_jurisdiction_db_error(tmp_path):
    """測試資料庫連線錯誤的情況。"""
    # 使用一個目錄路徑作為 db_path 會導致 sqlite3.OperationalError
    invalid_path = str(tmp_path) 
    
    with pytest.raises(sqlite3.OperationalError):
        audit_jurisdiction(invalid_path)

def test_audit_jurisdiction_limit(mock_db):
    """測試 limit 參數是否生效。"""
    conn = sqlite3.connect(mock_db)
    cursor = conn.cursor()
    
    # 建立 5 個不同的重疊主題
    for i in range(5):
        tid = f"T{i}"
        cursor.execute(f"INSERT INTO kg_nodes VALUES ('{tid}', 'Topic {i}'), ('A{i}1', 'A1'), ('A{i}2', 'A2')")
        cursor.execute(f"INSERT INTO kg_edges VALUES ('{tid}', 'CO_REGULATES', 'A{i}1'), ('{tid}', 'CO_REGULATES', 'A{i}2')")
    
    conn.commit()
    conn.close()

    # 設定 limit=2
    result = audit_jurisdiction(mock_db, limit=2)
    assert len(result["overlaps"]) == 2
