# No ROI Without a Counterfactual
> ✅ Published on [docs.redhat.com/learn/ai-quickstarts](https://www.docs.redhat.com/learn/ai-quickstarts) — part of the **Red Hat AI Quickstart** catalog. Source: `rhpds/showroom` via `ai-quickstart-pub`.

Score value claims on Red Hat OpenShift against six evidence invariants — only ROI with a baseline, counterfactual, and cost-to-realize reaches the portfolio.

## Table of Contents

- [Overview](#overview)
- [Detailed description](#detailed-description)
  - [See it in action](#see-it-in-action)
  - [Architecture diagrams](#architecture-diagrams)
- [Requirements](#requirements)
  - [Minimum hardware requirements](#minimum-hardware-requirements)
  - [Minimum software requirements](#minimum-software-requirements)
  - [Required user permissions](#required-user-permissions)
- [Deploy](#deploy)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Validating the deployment](#validating-the-deployment)
  - [Delete](#delete)
- [Repository structure](#repository-structure)
- [References](#references)
- [Technical details](#technical-details)
- [Tags](#tags)

## Overview

Every quarter produces slides that say "this platform saved $2M" — but few can answer the three questions a CFO asks: saved relative to **what**, attributed **how**, and what did it **cost** to get the saving. This quickstart deploys a value-evidence scorer on Red Hat OpenShift that enforces those answers mechanically. Six invariants decide whether a claim is **value-eligible** or **directional** (visible, worth $0 in totals), keeping gross, attributable, and confidence-adjusted figures separate and stating assumptions alongside results.

## Detailed description

Organizations route value reporting through spreadsheets and slide decks with no shared ledger. Bills and claimed savings arrive as aggregate numbers, with no path back to the baseline, counterfactual, or evidence kind that justifies the attribution. Reviews become guesswork: was it the platform, a market shift, or an overlapping team initiative?

This quickstart deploys the value-evidence scorer as a service on Red Hat OpenShift. Callers submit claims (`outcome_id`, `metric`, `currency`, `period`, `baseline`, `counterfactual`, `attribution_share`, `evidence`, `cost_to_realize`, `status`) to `/api/v1/claims`; the scorer evaluates each through six invariants and serves the scorecard from `/api/v1/scorecard`. The scorecard reports per-claim verdicts (value-eligible vs directional), the three value figures kept separate, net of cost-to-realize, and an explicit `assumptions_and_gaps` list. Portfolio totals include only accepted, same-currency, same-period claims — mixed totals are refused, not silently converted.

Typical deployment: finance or value-management teams define claims and policy; platform engineers operate the scorer and its evidence-kind calibration. In a workshop, the scorer makes the slide-claim vs defensible-claim distinction visible in one `curl` sequence.

### See it in action

Live validation verified the full scorer lifecycle locally and on-cluster (see `tests/integration/test_scorecard.py`):

* **Interactive demo:** After install, the scorer Route is at the `value-evidence` service — submit a draft slide-claim (no baseline, no counterfactual) and an accepted evidenced claim, then read `/api/v1/scorecard` to see the $2M wish scored directional at $0 and the $50k claim counted, reduced by attribution, confidence, and cost. See [Validating the deployment](#validating-the-deployment).
* **API demo (3 min):** `curl` sequence — submit slide-claim, submit defensible claim, read scorecard — is reproducible with the same section.
* **Walkthrough:** [Architecture & workflow](docs/ARCHITECTURE.md) describes the six invariants and honesty rules.

### Architecture diagrams

![Value claims flow through six invariants to a scorecard that states its assumptions](docs/images/architecture.svg)

*Architecture: claim (baseline + counterfactual + attribution + evidence) → scorer (six invariants: INV1 baseline/counterfactual, INV2 separate figures, INV3 confidence from evidence kinds, INV4 100% cap, INV8 accepted-only totals, INV9 no mixed-currency) → scorecard API + journal/metrics. Policy (`policy.yaml`) provides declared confidence weights.*

Diagram source: `docs/ARCHITECTURE.md`'s `flowchart LR` (Claim → Scorer invariants → Scorecard + Journal). Re-export with `npx @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg`.

## Requirements

### Minimum hardware requirements

**Application (scorer):**

* CPU: 100m request / 1000m limit
* Memory: 128Mi request / 256Mi limit
* No GPU required
* No persistent storage required (in-memory claims and journal; optional external store via future extension)

### Minimum software requirements

* Red Hat OpenShift 4.14 or later (tested: 4.16+)
* `oc` CLI 4.14+ (authenticated to your cluster)
* `helm` CLI 3.12+
* Python 3.11+ on the workstation for local validation (`make test-all`)

### Required user permissions

This quickstart is deployable by **regular project users with standard permissions** — no cluster-admin access required.

Sufficient permissions:

* Create a project/namespace on the target cluster
* Create Deployments, Services, Routes, Secrets, and ConfigMaps inside that namespace
* Deploy Helm charts to that namespace

No `ClusterRole` or cluster-scoped creation is needed by the chart.

## Deploy

### Prerequisites

Before deploying, ensure you have:

* Access to a Red Hat OpenShift cluster (meet [Minimum software requirements](#minimum-software-requirements))
* `oc` and `helm` CLIs installed and `oc` logged in (`oc whoami` succeeds)
* Network egress from the scorer pod to any upstream evidence sources you plan to integrate (the scorer itself has no external data dependency)

### Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/jkershawrh/value-evidence-quickstart.git
   cd value-evidence-quickstart
   ```

2. Create a new project:

   ```bash
   PROJECT="value-evidence-demo"
   oc new-project ${PROJECT}
   ```

3. Install with Helm:

   ```bash
   helm install scorer ./chart --namespace ${PROJECT}
   ```

   To override the evidence-kind calibration (declared defaults in `src/policy.yaml`):

   ```bash
   helm upgrade scorer ./chart --namespace ${PROJECT} \
     --set-file policy.config="$(pwd)/src/policy.yaml"
   ```

   See `src/policy.yaml` for confidence weights per evidence kind (customer-telemetry 0.9, vendor-claim 0.1, etc.). Changing one is a decision record and version bump, not a silent edit.

4. Wait for rollout:

   ```bash
   oc rollout status deploy/value-evidence -n ${PROJECT} --timeout=180s
   ```

### Validating the deployment

1. Check pods:

   ```bash
   oc get pods -n ${PROJECT}
   # expect: value-evidence-... 1/1 Running
   ```

2. Get the scorer URL (OpenShift Route, edge TLS):

   ```bash
   SCORER_URL="https://$(oc get route value-evidence -n ${PROJECT} -o jsonpath='{.spec.host}')"
   echo "${SCORER_URL}"
   ```

3. Submit the slide-claim vs defensible claim and read the scorecard:

   ```bash
   curl -sf -H 'Content-Type: application/json' \
     -d '{"claim_id":"slide","outcome_id":"ticket-time","metric":"hours","currency":"USD","period":"2026-Q4","claimed_value":2000000,"status":"draft"}' \
     "${SCORER_URL}/api/v1/claims" | jq .

   curl -sf -H 'Content-Type: application/json' \
     -d '{"claim_id":"defensible","outcome_id":"ticket-time-q4","metric":"hours","currency":"USD","period":"2026-Q4","claimed_value":50000,"status":"accepted","baseline":{"mean_handle_time_hours":4.0,"source":"customer ITS 2025"},"counterfactual":"handle time unchanged; no other automation in period","attribution_share":0.7,"cost_to_realize":5000,"evidence":[{"kind":"customer-telemetry","source":"its-q4"}]}' \
     "${SCORER_URL}/api/v1/claims" | jq .

   curl -sf "${SCORER_URL}/api/v1/scorecard" | jq .
   ```

   Expected: the `slide` claim scores `directional` with `net_value: 0`; the `defensible` claim scores `value-eligible` with `gross_value: 50000`, `attributable_value: 35000`, and net of cost. Portfolio counts only the defensible claim. See `docs/ARCHITECTURE.md` for the six invariants.

4. Local validation (no cluster required):

   ```bash
   python3 -m pip install pyyaml pytest
   make test-all
   VE_CONFIG=src/policy.yaml python3 src/scorer.py
   ```

### Delete

Remove the deployment and, optionally, its project:

```bash
helm uninstall scorer --namespace ${PROJECT}
oc delete project ${PROJECT}  # if you created it for this demo
```

No cluster-scoped resources remain (the chart creates none).

## Repository structure

```
.
├── chart/                    # Helm chart
│   ├── Chart.yaml            # Chart metadata + appVersion
│   ├── values.yaml           # Policy config, image, resource defaults
│   └── templates/            # Deployment, Service, Route, ConfigMap, helpers
├── contracts/                # OpenAPI contract(s) for the scorer API
│   └── openapi/
├── docs/
│   ├── images/               # Architecture diagrams (keep < 200 KiB each)
│   │   └── architecture.svg  # Re-export via mermaid-cli when diagram changes
│   ├── ARCHITECTURE.md       # Scorer internals (six invariants, honesty rules)
│   └── ATTRIBUTION.md        # Upstream attributions
├── src/
│   ├── scorer.py             # The scorer — HTTP service + six invariants
│   ├── policy.yaml           # Evidence-kind confidence weights (declared, versioned)
│   ├── Containerfile         # UBI-based image (non-root, readOnlyRootFilesystem)
│   └── requirements.txt
└── tests/                    # Five-stage validation matrix (CDD→publication, red/green)
```

## References

* [value-evidence-framework](https://github.com/jkershawrh/value-evidence-framework) — ten core invariants, synthetic-claim policy, ADR 0002 calibration
* [evidence-gate-quickstart](https://github.com/jkershawrh/evidence-gate-quickstart) — preregistration companion (hypothesis before period starts)
* [Red Hat OpenShift AI — Model serving](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/latest/html/serving_models_in_red_hat_openshift_ai/index)
* [Red Hat OpenShift Documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.16/html-single/overview/index)

## Technical details

The scorer's behavior is the contract in `src/policy.yaml` plus six invariants (tested):

* **INV1** — no financial result without explicit baseline AND counterfactual. Missing either → `directional`.
* **INV2** — gross, attributable, and confidence-adjusted stay SEPARATE. A 70% share reports 70% as attributable — never quietly upgraded to gross.
* **INV3** — confidence from evidence kinds only (customer-telemetry 0.9, vendor-claim 0.1). Magnitude never upgrades confidence: a $5M claim on one benchmark scores below a $5k claim on customer telemetry.
* **INV4** — outcome IDs are stable; attribution shares on one outcome capped at 100% — two teams cannot save the same dollar.
* **INV8** — only `accepted` claims count in totals; everything else is `directional`: visible, labeled, worth $0 in the portfolio number.
* **INV9** — mixed currency or period totals are refused, not silently converted.

Honesty rules (tested and part of the grade): every invariant can reject; portfolio totals enforce INV9 currency/period grouping; assumptions and gaps are stated in `assumptions_and_gaps`.

Evidence-driven quality model: `tests/validation_matrix.yaml` → `tests/claim_registry.yaml` → BDD scenarios, exercised as red/green per `docs/ARCHITECTURE.md`.

## What this does not claim

The validation follows the same honesty rules the scorer enforces. Each rule is tested and part of the factory's grade:

* The confidence weights **do not** reflect measured evidence quality — they are declared conventions from the source framework's ADR discipline. Changing one is a decision record and version bump, not a tweak.
* The scorer **does not** judge claim truth — only structure. A fabricated baseline with a plausible counterfactual passes; verifying evidence is the [evidence-gate]'s preregistration discipline, a different component.
* Attribution shares **do not** represent findings — they are inputs whose arithmetic the scorer only enforces (capped at 100% per outcome).
* Scoring claims this way **does not** guarantee better investment decisions — no evaluation with a human baseline exists; the scorer enforces structure, it cannot prove structured claims are truer ones.
* Overhead **does not** have a measured baseline yet — `tests/benchmark_rubric.yaml` is empty until a target-environment run is recorded.

See `tests/claim_registry.yaml` for the full honesty matrix.

[evidence-gate]: https://github.com/jkershawrh/evidence-gate-quickstart

## The contract

The scorer's environment is the service's contract with its operator. Every expected key must be set either in the Helm `values.yaml` or as an environment variable:

| Env var | Meaning |
|---|---|
| `VE_LISTEN` | listen address, default `0.0.0.0:8080` |
| `VE_CONFIG` | policy YAML — evidence-kind confidence weights (declared, versioned, never silently edited) |

Values are never baked into the image; see [Validating the deployment](#validating-the-deployment) for config wiring.

## Tags

* **Title:** No ROI Without a Counterfactual
* **Description:** Score value claims against six evidence invariants — baseline, attribution, and cost-to-realize — on Red Hat OpenShift
* **Industry:** Cross-industry
* **Product:** Red Hat OpenShift
* **Use case:** Value Realization — Evidence-First ROI Scorecards
* **Partner:** N/A

---

### Attribution & maintenance plan

* **Attribution:** This implementation adapts the evidence-gating and scoring discipline from the `value-evidence-framework` (ten invariants, synthetic-claim policy, ADR 0002 calibration) and pairs with the `evidence-gate-quickstart`. The six-invariant scorer design is original to this repo. See `docs/ATTRIBUTION.md` for contributor attributions.
* **Maintenance plan:** Owned by the praxis-lab factory contributors under `jkershawrh/praxis-lab`'s maintainers. The chart's `appVersion` tracks the scorer image; calibration compatibility is validated against the upstream framework's pinned versions in `docs/ARCHITECTURE.md`. Issues and PRs welcome; releases follow `CHANGELOG.md` when present.

> **Status:** `work-in-progress` — not yet submitted to the AI Quickstart Catalog. See `docs/ATTRIBUTION.md` for contributor attributions; `docs/images/architecture.svg` is mermaid-rendered from `docs/ARCHITECTURE.md`.
