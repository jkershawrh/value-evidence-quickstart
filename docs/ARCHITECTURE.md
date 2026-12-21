# Value Evidence — Architecture

Claims enter with baseline, counterfactual, attribution, evidence, and cost. Six invariants decide whether a claim is value-eligible or directional; only the former contributes to portfolio totals.

```mermaid
flowchart LR
    Claim([Claim<br/>baseline + counterfactual<br/>attribution + evidence]) --> Scorer

    subgraph Scorer["Value-Evidence Scorer"]
        INV1{{"INV1<br/>baseline & counterfactual<br/>required"}}
        INV2{{"INV2<br/>gross / attributable<br/>/ adjusted stay separate"}}
        INV3{{"INV3<br/>confidence from<br/>evidence kinds only"}}
        INV4{{"INV4<br/>shared outcome ≤100%"}}
        INV8{{"INV8<br/>only accepted<br/>counts"}}
        INV9{{"INV9<br/>no mixed-currency<br/>totals"}}
        Card[(Scorecard<br/>per-claim verdict + net<br/>portfolio + gaps)]
    end

    Scorer --> Backend([Scorecard API<br/>/api/v1/scorecard])
    Scorer --> Journal[/"Journal + /api/v1/journal<br/>+ Prometheus /metrics"/]

    classDef claim fill:#EEF2FF,stroke:#4F46E5;
    classDef scorer fill:#1E1B4B,stroke:#1E2761,color:#fff;
    class Claim claim;
    class Scorer scorer
```

Re-export the image committed at `docs/images/architecture.svg`:

```bash
npx --yes @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg
# or extract the block above to /tmp/mermaid.mmd and render:
# npx @mermaid-js/mermaid-cli -i /tmp/mermaid.mmd -o docs/images/architecture.svg
```

No secret store is required to render — `mermaid-cli` is sufficient. See `docs/images/README.md` for re-export hygiene.

## Honesty rules (the contract this diagram encodes)

Every rule is tested:

* No baseline or no counterfactual → `directional`, net `0` — never silently eligible — `tests/unit/test_scorer.py`
* Gross, attributable, confidence-adjusted stay separate — never upgraded — `tests/unit/test_scorer.py`
* Confidence from evidence kinds only (customer-telemetry 0.9, vendor-claim 0.1) — magnitude never upgrades confidence — `tests/unit/test_scorer.py`
* Shared outcome shares capped at 100% — `tests/unit/test_scorer.py`
* Only `accepted` claims count in portfolio totals — drafts are directional `0` — `tests/unit/test_scorer.py`
* Mixed currency or period totals are refused, not converted — `tests/unit/test_scorer.py`
