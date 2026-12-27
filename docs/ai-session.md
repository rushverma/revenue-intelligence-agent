# AI session record

Curated record of design and implementation. The pipeline and question interface have been tested against the supplied export.

| Human direction | Codex response | Status |
|---|---|---|
| Keep the work within one hour and reduce reviewer effort. | Proposed a local CLI and a worked example in the README. | Design drafted |
| Use one agent, one specification, explicit decision boundaries and independent verification. | Separated metric rules from agent instructions and added hand-calculated checks. | Design drafted |
| Reuse lightweight engineering practices. | Proposed named checks and a single implementation of each metric. | Pipeline tested |

The excerpts below quote the project owner’s prompts. The accompanying notes summarize decisions and checks.

## Discovery review

The owner requested explicit gaps, inconsistencies and judgment calls before implementation. Codex profiled the original export using standard-library Python. A first comparison found 43 IDs with different status strings. Comparing normalized meanings reduced that to 16 contradictions. The initial exclusion of all 43 was discarded.

The review also compared both FX directions, date conventions and active-account definitions. Codex cross-checked 2024 paid revenue from three currency subtotals. See [results and reproduction steps](discovery.md). At discovery, D1–D7 were proposals. Application tests had yet to run.

## Duplicate resolution review

> Once you normalize it, that essentially becomes an equivalent duplicate.

**Human intervention · D1 approved for the demo.** Codex initially described removing exact copies before normalizing status. After reviewing [three invoice pairs](discovery.md#reconcile-the-invoice-count), I asked why we needed two deduplication steps when both kinds of repeats become identical after normalization.

**What changed.** The [invoice contract](../specs/specification.md#clean-invoices) now makes one comparison after normalization explicit. The distinction between raw and equivalent duplicates remains useful for auditing. Preserve identifiers and unknown tokens so normalization cannot erase genuine differences.

**Verification.** Codex compared all 19 fields after normalization in a separate discovery check. It produced the same 4,984 retained IDs as the original profiler. Reversing input order preserved the retained IDs and 16 quarantined IDs. This validates the proposed ordering on this export. The subsequent pipeline checks are recorded below.

## FX review

> we should have a conversion rate files per day for each currency at the usd rate?

I asked how daily currency rates should affect historical revenue. The brief permits fixed rates, so I approved a separate rate file for the demo. The [FX contract](../specs/specification.md#fx-reference-contract) explains how to introduce dated rates later. The [invoice comparison](discovery.md#invoice-level-fx-check) keeps the unresolved source discrepancy visible.

## Reporting cutoff review

**Initial gap.** The first profile tested ambiguous date formats. It left open whether timezone conversion could move an invoice into a different reporting year.

**Human intervention.** I asked Codex to check the risk across Eastern, Pacific and UTC systems. For example, treating a January 1 calendar date as midnight UTC would shift it to December 31 in both US zones.

**What changed.** Codex checked all 10,250 [date fields](discovery.md#could-timezone-conversion-change-the-revenue-year). None carried a time or offset. The approved [D8 rule](../specs/specification.md#period-boundaries) preserves the supplied date and rejects unexpected timestamps. This keeps timestamp ingestion outside the demo while making the cutoff assumption testable.

**Verification.** Codex ran the profiler with each host timezone below and compared the complete outputs byte for byte. All three matched. To repeat the check from the repository root, run this in Bash or Zsh.

```sh
(
  set -e
  results=$(mktemp -d)
  for zone in UTC America/New_York America/Los_Angeles; do
    TZ="$zone" python3 -X utf8 docs/profile_ledger.py case-study/cloudnova_invoices.csv > "$results/${zone##*/}"
  done
  cmp "$results/UTC" "$results/New_York"
  cmp "$results/UTC" "$results/Los_Angeles"
  echo "All three profiles match."
)
```

**What remains open.** This checks the profiler on the supplied export. Only the source owners can confirm how timestamps became dates upstream. Finance still needs to confirm the closing timezone and whether invoice dates represent booked revenue.

## Customer identity review

I asked whether a generated customer ID or a composite key would resolve conflicting account names. After reviewing the ledger, I kept account-level reporting for D5 and reserved [customer mapping](architecture.md#customer-identity) for when source owners can validate the relationships.

## Pipeline verification

After specification approval, Codex wrote small invoice fixtures, implemented normalization in Python and built the DuckDB views. The first fixture run lacked the rate file in the temporary test directory. Using the repository inputs fixed setup. Profiling then identified slow value-by-value loading. Bulk transfer preserved exact ledger totals.

The [pipeline checks](../README.md#run-the-demo) passed under UTC, America/New_York and America/Los_Angeles. A separate full-export reversal produced identical invoice, quarantine and snapshot results after excluding positional row references. The query interface was outside this phase.

## Question interface

Codex implemented the six stakeholder questions using fixed SELECT templates and bound calendar dates. During review, a generic request for average MRR could select the leading region even when the user did not request a regional comparison. The matcher now requires that intent explicitly. The [question tests](../tests/test_agent.py) check the answers, paraphrases, SQL replay and refusal of unsupported filters or write requests.

## Modularity review

I asked Codex to centralize shared logic. The [module guide](architecture.md#where-to-change-a-rule) identifies where each rule lives. Comparing all six demo answers before and after the refactor showed unchanged figures. The revenue and refund queries now read the same financial components from the invoice view.

## Evaluation

Codex ran `python -m app` and `python -m unittest discover -s tests -v` in a fresh virtual environment with the pinned dependency. All six question checks passed, including SQL replay. A fixture covers the low-CSAT threshold absent from the top five. The CLI rejected an attempted write with exit code 2.

The initial evaluation ran 25 tests. A single-SELECT guardrail check brought the suite to 26. During final review, Codex added two regression tests for stakeholder paraphrases and partial calendar years. Reversing the plan order now gives the same churn comparison. The 2027 revenue answer warns that the ledger ends on July 23.

**Latest run — 28 tests, 27 passes and one expected failure.** The expected failure concerns conflicting signup dates. A separate passing check verifies the conflict count.
