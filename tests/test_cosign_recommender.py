import sys
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add scripts directory to sys.path as requested to allow direct import
# This assumes the directory structure: project_root/scripts/cosign_recommender.py
scripts_dir = str(Path(__file__).resolve().parent.parent / "scripts")
if scripts_dir not in sys.path:
    sys.path.append(scripts_dir)

import cosign_recommender
import pytest

@pytest.fixture
def mock_auth_data():
    """提供模擬的 authority_resolver 回傳資料。"""
    return {
        "units": [
            {"unit_name": "主辦單位A", "parent_code": "P01"},
            {"unit_name": "會辦單位B", "parent_code": "P01"},
            {"unit_name": "會辦單位C", "parent_code": "P02"},
        ],
        "co_regulates": [
            {"dst_label": "共管單位D", "rel_type": "CO_REGULATES_UNIT"},
            {"dst_id": "共管單位E", "rel_type": "CO_REGULATES_UNIT"},
        ],
        "primary_agencies": ["機關1", "機關2"],
        "evidence": ["依據1"],
    }

@pytest.fixture
def mock_db_connection():
    """提供模擬的資料庫連線與執行結果。"""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.execute.return_value = mock_cursor
    # 預設回傳一個包含 JSON 字串的 list (模擬 MATCH_CROSS_MINISTRY_RULE 的結果)
    mock_cursor.fetchone.return_value = [json.dumps([{"rule_id": "RULE_001", "content": "測試規則"}])]
    return mock_conn

def test_recommend_cosign_empty_input():
    """測試輸入為空字串時的邊界情況。"""
    result = cosign_recommender.recommend_cosign("dummy_path", "")
    assert result["query"] == ""
    assert result["lead_unit"] is None
    assert result["cosign_units"] == []
    assert result["rule_matches"] == []

def test_recommend_cosign_success(mock_auth_data, mock_db_connection):
    """測試正常流程：包含單位排序、分數計算與規則匹配。"""
    db_path = "fake_db.db"
    summary = "測試採購摘要"

    with patch("cosign_recommender.resolve_authority", return_value=mock_auth_data), \
         patch("cosign_recommender.get_connection", return_value=mock_db_connection):
        
        result = cosign_recommender.recommend_cosign(db_path, summary)

        # 驗證查詢內容
        assert result["query"] == summary
        
        # 驗證單位排序邏輯
        # Unit A (3), Unit B (3), Unit C (3), Unit D (2), Unit E (2)
        # 第一名應為 Unit A (依據 Counter 插入順序或分數)
        assert result["lead_unit"]["unit_name"] == "主辦單位A"
        assert result["lead_unit"]["score"] == 3
        assert len(result["cosign_units"]) >= 1
        
        # 驗證規則匹配 (來自 mock_db_connection)
        assert len(result["rule_matches"]) == 1
        assert result["rule_matches"][0]["rule_id"] == "RULE_001"
        
        # 驗證資料庫連線已關閉
        mock_db_connection.close.assert_called_once()

def test_recommend_cosign_db_exception(mock_auth_data):
    """測試資料庫執行發生異常時的錯誤處理 (應捕捉 Exception 並回傳空規則)。"""
    db_path = "fake_db.db"
    summary = "測試異常"

    with patch("cosign_recommender.resolve_authority", return_value=mock_auth_data), \
         patch("cosign_recommender.get_connection") as mock_get_conn:
        
        mock_conn = MagicMock()
        mock_get_conn.return_value = mock_conn
        # 模擬執行 SQL 時拋出異常
        mock_conn.execute.side_effect = Exception("Database connection lost")

        # 函式內部應捕捉 Exception 並繼續執行 (rule_matches 會是空)
        result = cosign_recommender.recommend_cosign(db_path, summary)

        assert result["rule_matches"] == []
        assert result["query"] == summary
        # 確保 finally 區塊有執行 close
        mock_conn.close.assert_called_once()

def test_recommend_cosign_no_rules_found(mock_auth_data, mock_db_connection):
    """測試資料庫查無規則匹配時的情況。"""
    db_path = "fake_db.db"
    summary = "無規則摘要"

    with patch("cosign_recommender.resolve_authority", return_value=mock_auth_data), \
         patch("cosign_recommender.get_connection", return_value=mock_db_connection):
        
        # 模擬 fetchone 回傳 None (查無資料)
        mock_db_connection.execute.return_value.fetchone.return_value = None

        result = cosign_recommender.recommend_cosign(db_path, summary)

        assert result["rule_matches"] == []
        assert result["query"] == summary
        mock_db_connection.close.assert_called_once()

def test_recommend_cosign_limit_applied(mock_auth_data, mock_db_connection):
    """測試 limit 參數是否正確應用於結果切片。"""
    db_path = "fake_db.db"
    summary = "測試 Limit"
    limit = 2

    with patch("cosign_recommender.resolve_authority", return_value=mock_auth_data), \
         patch("cosign_recommender.get_connection", return_value=mock_db_connection):
        
        result = cosign_recommender.recommend_cosign(db_path, summary, limit=limit)

        # 檢查 primary_agencies, rule_matches, evidence 是否受 limit 限制
        assert len(result["primary_agencies"]) <= limit
        assert len(result["rule_matches"]) <= limit
        assert len(result["evidence"]) <= limit
        
        # 檢查 cosign_units 數量
        # ranked_units 長度最大為 limit (2)，lead_unit 取 1 個，cosign_units 取剩餘
        assert len(result["cosign_units"]) <= limit - 1
