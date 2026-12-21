"""End-to-end: the scorer over HTTP — the CFO conversation as one scorecard."""

import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def server():
    s = load("scorer_e2e", SRC / "scorer.py")
    s._claims.clear()
    s._journal.clear()
    server = s.Server(("127.0.0.1", 0), s.Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield s, port
    server.shutdown()


def post(port, path, payload):
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
        return json.loads(response.read())


GOOD = {
    "outcome_id": "ticket-handle-time", "metric": "hours-saved",
    "currency": "USD", "period": "2026-Q4",
    "baseline": {"mean_handle_time_hours": 4.0, "source": "customer ITS 2025"},
    "counterfactual": "handle time unchanged; no other automation in the period",
    "attribution_share": 0.7, "cost_to_realize": 5000, "status": "accepted",
    "evidence": [{"kind": "customer-telemetry", "source": "its-q4"}],
}


def test_the_cfo_conversation_over_http(server):
    s, port = server

    # 1. the slide-claim: big number, no counterfactual, draft status
    status, _ = post(port, "/api/v1/claims",
                     dict(GOOD, claim_id="slide", claimed_value=2_000_000,
                          counterfactual=None, baseline=None, status="draft"))
    assert status == 201

    # 2. the defensible claim: smaller, evidenced, accepted
    #    (distinct outcome so the INV4 cap cannot interfere)
    status, _ = post(port, "/api/v1/claims",
                     dict(GOOD, claim_id="defensible", claimed_value=50000,
                          outcome_id="handle-time-q4"))
    assert status == 201

    # 3. the scorecard: the $2M wish is directional and worth $0 in totals;
    #    the $50k claim counts, reduced by attribution, confidence, and cost
    card = get(port, "/api/v1/scorecard")
    rows = {r["claim_id"]: r for r in card["scorecard"]}
    assert rows["slide"]["verdict"] == "directional"
    assert rows["slide"]["net_value"] == 0.0
    assert rows["defensible"]["verdict"] == "value-eligible"
    assert rows["defensible"]["gross_value"] == 50000
    assert rows["defensible"]["attributable_value"] == 35000
    assert rows["defensible"]["confidence_adjusted_value"] <= 35000
    assert rows["defensible"]["net_value"] == \
        rows["defensible"]["confidence_adjusted_value"] - 5000

    # 4. the portfolio counts only the defensible claim
    assert card["portfolio"]["claims_counted"] == 1
    assert card["portfolio"]["gross_total"] == 50000
    assert card["portfolio"]["net_total"] < 50000

    # 5. and the gaps are stated, not hidden
    assert any("INV1" in f for f in card["assumptions_and_gaps"])
    assert any("INV8" in f for f in card["assumptions_and_gaps"])


def test_malformed_claims_are_refused(server):
    s, port = server
    status, body = post(port, "/api/v1/claims", {"claim_id": "x"})
    assert status == 400 and "outcome identity" in body["error"]
