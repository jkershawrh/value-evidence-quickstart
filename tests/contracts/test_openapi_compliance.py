"""Contract test stub — implement against contracts/openapi/value-evidence-quickstart.yaml."""

import json
from pathlib import Path

import yaml

CONTRACT = (
    Path(__file__).resolve().parents[2]
    / "contracts" / "openapi" / "value-evidence-quickstart.yaml"
)


def test_openapi_loads():
    with open(CONTRACT) as handle:
        contract = yaml.safe_load(handle)
    assert contract["openapi"].startswith("3.")


def test_contract_declares_invariants_and_evidence_kinds():
    with open(CONTRACT) as handle:
        contract = yaml.safe_load(handle)
    desc = json.dumps(contract)
    for kind in ("customer-telemetry", "customer-input", "benchmark", "vendor-claim"):
        assert kind in desc
    scorecard = contract["paths"]["/api/v1/scorecard"]["get"]["description"]
    assert "DIRECTIONAL" in scorecard and "refused" in scorecard.lower()
