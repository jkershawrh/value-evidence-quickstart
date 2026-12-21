# No ROI Without a Counterfactual

Every quarter produces slides that say "this platform saved $2M." Almost none
of them can answer the three questions a CFO asks: saved relative to **what**,
attributed **how**, and what did it **cost** to get the saving. The framework
this distills ([value-evidence-framework]) calls those *baseline*,
*counterfactual/attribution*, and *cost-to-realize* — and it refuses, by
design, to turn activity into proven ROI.

This scorer enforces that refusal mechanically. Six invariants, each able to
reject a claim:

| Invariant | What it refuses |
|---|---|
| **1** | a value with no baseline or no counterfactual — *a wish with numbers* |
| **2** | quietly upgrading attributable to gross — the three figures (gross, attributable, confidence-adjusted) stay separate |
| **3** | confidence upgrading because the number is big — confidence comes from **evidence kinds** only: a $5M claim on one benchmark scores below a $5k claim on customer telemetry |
| **4** | two teams saving the same dollar — attribution shares on one outcome are capped at 100% |
| **8** | drafts counting — only **accepted** claims total; everything else is *directional*: visible, labeled, worth $0 |
| **9** | silent currency conversion — mixed-currency or mixed-period totals are **refused** |

The scorecard states its assumptions and missing evidence alongside the
results — because a scorecard that hides what it doesn't know is the thing
this replaces.

## Run it

```sh
python3 -m pip install pyyaml pytest
make test-all                                     # the five-stage matrix
VE_CONFIG=src/policy.yaml python3 src/scorer.py
# the slide-claim vs the defensible claim:
curl -s localhost:8080/api/v1/claims -H 'Content-Type: application/json' \
  -d '{"claim_id":"slide","outcome_id":"ticket-time","metric":"hours","currency":"USD","period":"2026-Q4","claimed_value":2000000,"status":"draft"}'
curl -s localhost:8080/api/v1/scorecard | python3 -m json.tool
```

## The contract

| Env var | Meaning |
|---|---|
| `VE_LISTEN` | listen address, default `0.0.0.0:8080` |
| `VE_CONFIG` | policy YAML — the evidence-kind confidence weights (declared, versioned, never silently edited) |

## What this does not claim

- **The confidence weights are declared defaults, not measurements.** The
  calibration (customer-telemetry 0.9, vendor-claim 0.1) is a starting
  convention from the source framework's ADR discipline; changing one is a
  decision record and a version bump, not a tweak.
- **The scorer judges claim STRUCTURE, not truth.** A fabricated baseline
  with a plausible counterfactual passes — verifying evidence is the
  [evidence-gate]'s preregistration discipline, a different component.
- **Attribution shares are inputs, not findings.** Who deserves 70% of an
  outcome is an organizational question the scorer only enforces the
  arithmetic of.

## Evidence

- [validation matrix](tests/validation_matrix.yaml)
- [claim registry](tests/claim_registry.yaml)

Provenance: distilled from [value-evidence-framework] (its ten core
invariants, its synthetic-claim policy, and ADR 0002's calibration
discipline). Pairs with the [evidence-gate]: preregister the value
hypothesis and measurement plan before the period starts, then score the
result here.

[value-evidence-framework]: https://github.com/jkershawrh/value-evidence-framework
[evidence-gate]: https://github.com/jkershawrh/evidence-gate-quickstart

Licensed under the [Apache License 2.0](LICENSE).
