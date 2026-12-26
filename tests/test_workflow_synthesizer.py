import sys
from pathlib import Path
import pytest
from unittest.mock import patch

# Add scripts directory to sys.path to allow direct import of workflow_synthesizer
# and its dependencies (authority_resolver, cosign_recommender)
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.append(str(SCRIPTS_DIR))

import workflow_synthesizer

def test_synthesize_workflow_empty_topic():
    """Test that an empty topic returns an empty step list."""
    result = workflow_synthesizer.synthesize_workflow("dummy.db", "")
    assert result["topic"] == ""
    assert result["steps"] == []

@patch("workflow_synthesizer.resolve_authority")
@patch("workflow_synthesizer.recommend_cosign")
def test_synthesize_workflow_no_data(mock_recommend, mock_resolve):
    """Test behavior when the underlying functions return no data."""
    mock_resolve.return_value = {}
    mock_recommend.return_value = {}

    result = workflow_synthesizer.synthesize_workflow("dummy.db", "test_topic")

    assert result["topic"] == "test_topic"
    assert result["total_steps"] == 0
    assert result["steps"] == []

@patch("workflow_synthesizer.resolve_authority")
@patch("workflow_synthesizer.recommend_cosign")
def test_synthesize_workflow_full_flow(mock_recommend, mock_resolve):
    """Test the complete workflow synthesis with all possible steps."""
    # Mocking resolve_authority to provide a trigger relationship
    mock_resolve.return_value = {
        "co_regulates": [
            {
                "rel_type": "TRIGGERS",
                "src_label": "Agency A",
                "dst_label": "Agency B",
                "evidence": "Law X"
            }
        ]
    }

    # Mocking recommend_cosign to provide lead, cosign units, and rules
    mock_recommend.return_value = {
        "lead_unit": {"unit_name": "Lead Agency", "source": "Regulation Y"},
        "cosign_units": [
            {"unit_name": "Unit 1"},
            {"unit_name": "Unit 2"},
            {"unit_name": "Unit 3"}
        ],
        "rule_matches": ["Rule Alpha"]
    }

    result = workflow_synthesizer.synthesize_workflow("dummy.db", "test_topic")

    assert result["topic"] == "test_topic"
    assert result["total_steps"] == 4

    # Step 1: Lead Unit
    assert result["steps"][0]["stage"] == "前置受理與源頭審查"
    assert result["steps"][0]["agency_or_unit"] == "Lead Agency"
    assert result["steps"][0]["basis"] == "Regulation Y"

    # Step 2: Trigger
    assert result["steps"][1]["stage"] == "跨部會法規連動銜接"
    assert result["steps"][1]["agency_or_unit"] == "Agency A ➔ Agency B"
    assert result["steps"][1]["basis"] == "Law X"

    # Step 3: Cosign Units
    assert result["steps"][2]["stage"] == "跨部會平行會辦"
    assert result["steps"][2]["agency_or_unit"] == "Unit 1、Unit 2、Unit 3"

    # Step 4: Rule Match
    assert result["steps"][3]["stage"] == "合規規則終審"
    assert result["steps"][3]["agency_or_unit"] == "跨部會合規規則引擎"
    assert result["steps"][3]["basis"] == "Rule Alpha"

@patch("workflow_synthesizer.resolve_authority")
@patch("workflow_synthesizer.recommend_cosign")
def test_synthesize_workflow_with_id_fallback(mock_recommend, mock_resolve):
    """Test that the synthesizer falls back to IDs if labels are missing."""
    mock_resolve.return_value = {
        "co_regulates": [
            {
                "rel_type": "TRIGGERS",
                "src_id": "ID_A",
                "dst_id": "ID_B",
                "evidence": "Law X"
            }
        ]
    }
    # Ensure lead_unit is None so the first step is the trigger
    mock_recommend.return_value = {}

    result = workflow_synthesizer.synthesize_workflow("dummy.db", "topic")
    # The trigger step should use the IDs because src_label is missing
    assert result["steps"][0]["agency_or_unit"] == "ID_A ➔ ID_B"

@patch("workflow_synthesizer.resolve_authority")
@patch("workflow_synthesizer.recommend_cosign")
def test_synthesize_workflow_limit_cosign_units(mock_recommend, mock_resolve):
    """Test that only up to 5 cosign units are included."""
    mock_resolve.return_value = {}
    mock_recommend.return_value = {
        "cosign_units": [{"unit_name": f"Unit {i}"} for i in range(10)]
    }

    result = workflow_synthesizer.synthesize_workflow("dummy.db", "topic")
    # Check the agency_or_unit string for the first 5 units
    expected_units = "Unit 0、Unit 1、Unit 2、Unit 3、Unit 4"
    assert result["steps"][0]["agency_or_unit"] == expected_units
