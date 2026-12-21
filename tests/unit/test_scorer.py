"""Unit tests: the six encoded invariants, each named for what it refuses."""

import importlib.util
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def load_scorer():
    spec = importlib.util.spec_from_file_location("scorer", SRC / "scorer.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["scorer"] = module
    spec.loader.exec_module(module)
    module._claims.clear()
    module._journal.clear()
    return module


GOOD = {
    "claim_id": "c1", "outcome_id": "ticket-handle-time", "metric": "hours-saved",
    "claimed_value": 50000, "currency": "USD", "period": "2026-Q4",
    "baseline": {"mean_handle_time_hours": 4.0, "n": 12000, "source": "customer ITS 2025"},
    "counterfactual": "handle time unchanged from baseline; no other automation shipped in the period",
    "attribution_share": 0.7, "cost_to_realize": 5000, "status": "accepted",
    "evidence": [{"kind": "customer-telemetry", "source": "its-export-q4"},
                 {"kind": "customer-input", "source": "vp-support-signed"}],
}


# --- INV1: baseline and counterfactual are mandatory ---------------------------

def test_no_counterfactual_is_not_a_value_claim():
    s = load_scorer()
    claim = dict(GOOD, counterfactual=None)
    s.submit_claim(claim)
    row = s.score_portfolio()["scorecard"][0]
    assert row["verdict"] == "directional"
    assert any("INV1" in f for f in row["findings"])
    assert "'saved' relative to what?" in " ".join(row["findings"])


# --- INV2: three figures stay separate ------------------------------------------

def test_gross_attributable_adjusted_stay_separate():
    s = load_scorer()
    s.submit_claim(dict(GOOD))   # gross 50000, share 0.7, conf ~0.97
    row = s.score_portfolio()["scorecard"][0]
    assert row["gross_value"] == 50000
    assert row["attributable_value"] == 35000          # 70% of gross
    assert row["confidence_adjusted_value"] < row["attributable_value"]
    assert row["net_value"] == row["confidence_adjusted_value"] - 5000


# --- INV3: confidence never upgrades on magnitude ---------------------------------

def test_a_big_number_with_thin_evidence_stays_disbelieved():
    s = load_scorer()
    s.submit_claim(dict(GOOD, claim_id="big",
                        claimed_value=5_000_000,
                        evidence=[{"kind": "benchmark", "source": "vendor-lab"}]))
    s.submit_claim(dict(GOOD, claim_id="small",
                        claimed_value=5000,
                        evidence=[{"kind": "customer-telemetry", "source": "its-q4"},
                                  {"kind": "customer-input", "source": "vp"}]))
    rows = {r["claim_id"]: r for r in s.score_portfolio()["scorecard"]}
    assert rows["big"]["confidence"] < rows["small"]["confidence"]
    assert rows["big"]["confidence"] <= 0.4   # benchmark only


# --- INV4: shared outcomes cannot exceed 100% --------------------------------------

def test_two_teams_cannot_both_save_the_same_dollar():
    s = load_scorer()
    s.submit_claim(dict(GOOD, claim_id="team-a", attribution_share=0.7))
    s.submit_claim(dict(GOOD, claim_id="team-b", attribution_share=0.5))  # 1.2 total
    rows = {r["claim_id"]: r for r in s.score_portfolio()["scorecard"]}
    assert all(r["verdict"] == "directional" for r in rows.values())
    assert any("INV4" in f for r in rows.values() for f in r["findings"])
    assert "cannot both have saved" in " ".join(f for r in rows.values()
                                                for f in r["findings"])


# --- INV8: only accepted claims count -------------------------------------------------

def test_draft_claims_are_directional_worth_zero():
    s = load_scorer()
    s.submit_claim(dict(GOOD, status="draft"))
    card = s.score_portfolio()
    assert card["directional_claims"] == ["c1"]
    assert card["portfolio"].get("claims_counted", 0) != 1
    assert "INV8" in " ".join(card["assumptions_and_gaps"])


# --- INV9: mixed currencies are refused, not converted ----------------------------------

def test_mixed_currency_totals_are_refused():
    s = load_scorer()
    s.submit_claim(dict(GOOD))
    # distinct outcome: this test exercises INV9, not the INV4 cap
    s.submit_claim(dict(GOOD, claim_id="c2", currency="EUR",
                        outcome_id="onboarding-time"))
    portfolio = s.score_portfolio()["portfolio"]
    assert "refused" in portfolio
    assert "INV9" in portfolio["refused"]
    assert sorted(portfolio["currencies"]) == ["EUR", "USD"]


# --- the happy path: a complete claim counts --------------------------------------------

def test_a_complete_claim_counts_net_of_cost():
    s = load_scorer()
    s.submit_claim(dict(GOOD))
    portfolio = s.score_portfolio()["portfolio"]
    assert portfolio["claims_counted"] == 1
    assert portfolio["net_total"] < portfolio["gross_total"]  # attribution + confidence + cost all bit
    assert portfolio["currency"] == "USD"
