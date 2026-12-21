"""A value-evidence scorer: no ROI without a counterfactual.

Every quarter produces slides that say "this platform saved $2M." Almost
none of them can answer the three questions a CFO asks: saved relative
to WHAT, attributed HOW, and what did it COST to get the saving. The
framework this component teaches (the value-evidence-framework) calls
those baseline, counterfactual/attribution, and cost-to-realize — and
it refuses, by design, to turn activity into proven ROI.

This scorer enforces that refusal mechanically. A value claim passes
through the invariants, and each one can REJECT:

  INARIANT 1  no financial result without an explicit baseline AND a
              counterfactual. "We saved $50k/month" with no statement
              of what would have happened otherwise is not a value
              claim; it is a wish with numbers.
  INARIANT 2  gross, attributable, and confidence-adjusted value stay
              SEPARATE. A 70% attribution share means the scorer
              reports 70% of gross as attributable — never quietly
              upgrades attributable to gross for the slide.
  INARIANT 3  confidence never upgrades because the calculated value
              is large. Confidence comes from evidence kinds, full
              stop: a $5M claim with one benchmark is less credible
              than a $5k claim with customer telemetry — and the
              scorer says so.
  INARIANT 4  outcome IDs are stable and shared value cannot exceed
              100%: two claims on the same outcome whose attribution
              shares sum past 1.0 are flagged, because two teams
              cannot both have saved the same dollar.
  INARIANT 8  only accepted, value-eligible claims count in totals;
              everything else is DIRECTIONAL — visible, labeled, and
              worth $0 in the portfolio number.
  INARIANT 9  values in different currencies or periods are never
              added together. The portfolio total is refused rather
              than silently converted.

The scorecard is the output: per-claim verdicts with each invariant's
finding, the three value figures kept separate, net of cost-to-realize,
and an explicit assumptions/missing-evidence list — because a scorecard
that hides what it doesn't know is the thing this replaces.
"""

import json
import logging
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

CONFIG_PATH = os.environ.get("VE_CONFIG", "/etc/value-evidence/policy.yaml")

log = logging.getLogger("value-evidence")

# --- state --------------------------------------------------------------------

_claims = {}
_journal = []


def record(event, **fields):
    entry = {"ts": time.time(), "event": event, **fields}
    _journal.append(entry)
    return entry


def load_config(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


CONFIG = {}

# evidence kinds carry intrinsic confidence weights; magnitudes never do
EVIDENCE_CONFIDENCE = {
    "customer-telemetry": 0.9,
    "customer-input": 0.7,
    "benchmark": 0.4,
    "vendor-claim": 0.1,
}


def submit_claim(claim):
    """Register a value claim. Returns the claim id or raises ValueError."""
    claim_id = claim.get("claim_id")
    if not isinstance(claim_id, str) or not claim_id:
        raise ValueError("claim_id is required")
    if claim_id in _claims:
        raise ValueError("claim already registered")
    for field in ("outcome_id", "metric", "currency", "period"):
        if not claim.get(field):
            raise ValueError(f"{field} is required — a claim without an "
                             "outcome identity cannot be scored")
    _claims[claim_id] = {
        "claim_id": claim_id,
        "outcome_id": claim["outcome_id"],
        "metric": claim["metric"],
        "claimed_value": float(claim.get("claimed_value", 0)),
        "currency": claim["currency"],
        "period": claim["period"],
        "baseline": claim.get("baseline"),
        "counterfactual": claim.get("counterfactual"),
        "attribution_share": float(claim.get("attribution_share", 1.0)),
        "cost_to_realize": float(claim.get("cost_to_realize", 0)),
        "evidence": claim.get("evidence") or [],
        "status": claim.get("status", "draft"),
    }
    record("submitted", claim=claim_id, outcome=claim["outcome_id"],
           status=_claims[claim_id]["status"])
    return claim_id


def confidence_of(claim):
    """Invariant 3: confidence from evidence kinds only, never magnitude."""
    if not claim["evidence"]:
        return 0.0, ["no evidence attached"]
    confidences = []
    notes = []
    for item in claim["evidence"]:
        kind = item.get("kind", "unknown")
        weight = EVIDENCE_CONFIDENCE.get(kind)
        if weight is None:
            weight = 0.0
            notes.append(f"unknown evidence kind: {kind}")
        else:
            notes.append(f"{kind}: {weight}")
        confidences.append(weight)
    # multiple independent kinds compound, capped at 1.0
    combined = 1.0
    for c in confidences:
        combined *= (1.0 - c)
    return round(1.0 - combined, 3), notes


def score_claim(claim, shares_by_outcome=None):
    """Score one claim through the invariants. Returns a verdict dict."""
    findings = []
    value_eligible = True

    # Invariant 1: baseline and counterfactual are mandatory
    if not claim.get("baseline"):
        findings.append("INV1: no baseline recorded — not a value claim")
        value_eligible = False
    if not claim.get("counterfactual"):
        findings.append("INV1: no counterfactual recorded — 'saved' relative to what?")
        value_eligible = False

    # Invariant 2: the three figures stay separate
    gross = claim["claimed_value"]
    attributable = round(gross * claim["attribution_share"], 2)
    confidence, evidence_notes = confidence_of(claim)
    adjusted = round(attributable * confidence, 2)

    # Invariant 4: shared outcomes cannot exceed 100%
    if shares_by_outcome is not None:
        total_share = shares_by_outcome.get(claim["outcome_id"], 0)
        if total_share > 1.0 + 1e-9:
            findings.append(
                f"INV4: outcome '{claim['outcome_id']}' is claimed at "
                f"{round(total_share * 100)}% across claims — two teams "
                "cannot both have saved the same dollar")
            value_eligible = False

    # Invariant 8: only accepted claims count
    if claim["status"] != "accepted":
        findings.append(
            f"INV8: status is '{claim['status']}' — DIRECTIONAL, excluded "
            "from portfolio totals")
        value_eligible = False

    net = round(adjusted - claim["cost_to_realize"], 2) if value_eligible else 0.0

    return {
        "claim_id": claim["claim_id"],
        "outcome_id": claim["outcome_id"],
        "verdict": "value-eligible" if value_eligible else "directional",
        "gross_value": gross,
        "attributable_value": attributable,        # INV2: separate figures
        "confidence_adjusted_value": adjusted,     # INV2: separate figures
        "confidence": confidence,
        "cost_to_realize": claim["cost_to_realize"],
        "net_value": net,
        "findings": findings,
        "evidence_basis": evidence_notes,
    }


def score_portfolio():
    """Score every claim; total only accepted, same-currency, same-period."""
    shares_by_outcome = {}
    for claim in _claims.values():
        shares_by_outcome[claim["outcome_id"]] = (
            shares_by_outcome.get(claim["outcome_id"], 0) + claim["attribution_share"])

    rows = [score_claim(c, shares_by_outcome) for c in _claims.values()]

    # Invariant 9: refuse mixed-currency or mixed-period totals
    eligible = [r for r in rows if r["verdict"] == "value-eligible"]
    currencies = {_claims[r["claim_id"]]["currency"] for r in eligible}
    periods = {_claims[r["claim_id"]]["period"] for r in eligible}
    totals = {}
    if eligible and len(currencies) == 1 and len(periods) == 1:
        totals = {
            "currency": currencies.pop(),
            "period": periods.pop(),
            "gross_total": round(sum(r["gross_value"] for r in eligible), 2),
            "attributable_total": round(sum(r["attributable_value"] for r in eligible), 2),
            "confidence_adjusted_total": round(sum(r["confidence_adjusted_value"] for r in eligible), 2),
            "net_total": round(sum(r["net_value"] for r in eligible), 2),
            "claims_counted": len(eligible),
        }
    elif eligible:
        totals = {
            "refused": "INV9: eligible claims span multiple currencies or "
                       "periods; totals are never silently converted",
            "currencies": sorted(currencies),
            "periods": sorted(periods),
        }

    assumptions = [f for r in rows for f in r["findings"]]
    return {
        "scorecard": rows,
        "portfolio": totals,
        "directional_claims": [r["claim_id"] for r in rows
                               if r["verdict"] == "directional"],
        "assumptions_and_gaps": assumptions,
    }


# --- http ---------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _respond(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return body if isinstance(body, dict) else None

    def do_GET(self):  # noqa: N802 - http.server naming
        path = self.path.rstrip("/")
        if path in ("/healthz", "/readyz"):
            self._respond(200, {"status": "ok", "claims": len(_claims)})
            return
        if path == "/api/v1/scorecard":
            self._respond(200, score_portfolio())
            return
        if path == "/api/v1/journal":
            self._respond(200, _journal[-100:])
            return
        self._respond(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802 - http.server naming
        path = self.path.rstrip("/")
        body = self._read_body()
        if body is None:
            self._respond(400, {"error": "body is not a JSON object"})
            return
        if path == "/api/v1/claims":
            try:
                claim_id = submit_claim(body)
            except ValueError as error:
                self._respond(400, {"error": str(error)})
                return
            self._respond(201, score_portfolio()["scorecard"][-1]
                          if _claims else {"claim_id": claim_id})
            return
        self._respond(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        return


class Server(ThreadingHTTPServer):
    request_queue_size = 128


def main():
    global CONFIG  # noqa: PLW0603 - set once
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stdout)
    CONFIG = load_config()
    listen = os.environ.get("VE_LISTEN", "0.0.0.0:8080")
    host, _, port = listen.rpartition(":")
    log.info("value-evidence scorer on %s, %d claim(s)", listen, len(_claims))
    Server((host or "0.0.0.0", int(port)), Handler).serve_forever()


if __name__ == "__main__":
    main()
