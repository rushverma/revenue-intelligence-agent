# CloudNova analytics specification

**Version 1.0 · Approved for the demo.** This specification defines the business rules and acceptance criteria.

## Data contract

Read [the original CSV](../case-study/cloudnova_invoices.csv) as text. Require the 19 named columns. Fail with a clear error on missing columns or malformed record structure. Keep the original data unchanged. Number data records from 1 after the header. Retain contact details only in the source. Do not expose them to query generation or diagnostic logs.

### Clean invoices

One row per resolved invoice ID. Apply D1 in this order.

1. Preserve all raw records and validate structure. Normalize recognized labels, booleans, dates and numeric formats on a working copy. Preserve identifier case and leading zeros. Keep the original token for unknown or invalid values during comparison so distinct inputs cannot merge through a shared null.
2. Compare all 19 source fields after normalization, excluding generated provenance. Keep unmapped source fields unchanged for comparison. Merge equal rows once and retain every source reference and warning. Report exact and spelling-only repeats separately for diagnostics.
3. If distinct versions still share an invoice ID, quarantine all versions with their references and reason. Do this before financial filters so a paid-only query cannot hide a pending contradiction. Apply financial rules only to resolved rows.

Use the [three ledger examples](../docs/discovery.md#reconcile-the-invoice-count) as regression cases. Reversing input order must preserve the resolved IDs, exclusions and totals.

| Fields | SQL type | Constraint or use |
|---|---|---|
| invoice_id, account_id | VARCHAR | Nonblank keys. Unique invoice_id. Missing keys go to quarantine. |
| invoice_date, signup_date | DATE | Follow D4 and D8. Preserve ambiguity flags as BOOLEAN. Invalid dates cannot support time filters or ranking. |
| status | VARCHAR | paid, pending, failed, refunded or void. Unknown status excludes the invoice from financial totals. |
| currency, amount_local | VARCHAR, DECIMAL(18,2) | USD, EUR or GBP. Refunds must be negative. Reject conflicting currency markers and invalid signs from monetary metrics. |
| amount_usd, net_usd | DECIMAL(22,4) | Signed local amount times FX. Net includes paid and refunded amounts. Other known statuses contribute zero. |
| plan, billing_cycle | VARCHAR | Starter, Pro or Enterprise. Monthly or annual. Flag unmapped values. |
| seats, discount_pct | INTEGER, DECIMAL(5,2) | Positive seats and discount from 0 through 100. Exclude incomplete MRR inputs from both sum and count. |
| region, churned, csat_score | VARCHAR, BOOLEAN, INTEGER | NA, LATAM, EMEA or APAC. Nullable churn. CSAT 1–5 or unknown. |
| payment_method | VARCHAR | Optional. Normalize credit card and credit_card to credit_card, ACH to ach, wire transfer to wire, and preserve invoice. |
| account_name, industry, support_tickets | Source only | No grouping by customer name. These fields are outside the six questions. |

### Account snapshot

At most one row per account ID. Choose the most recent dated invoice on or before the reporting cutoff before filtering on churn or payment. Never substitute an older paid row for a newer pending one. Exclude latest-date ties and report the affected ID count. Carry the selected invoice ID, date, plan, region, churn and CSAT. Compute monthly USD MRR as DECIMAL(22,4) under MRR-01. Neither FX nor the annual billing multiplier applies to USD list prices.

Label the result **estimated MRR per account ID**. Report [snapshot warnings](../docs/discovery.md#test-the-account-assumption) for multiple names per retained ID, latest retained invoices over 365 days before cutoff and newer quarantined invoices through cutoff. Keep these IDs in the estimate. Do not infer cancellation from age or payment status. Keep `account_id` as supplied. Do not generate customer IDs or combine mutable attributes into a customer key. See the [customer identity design](../docs/architecture.md#customer-identity).

### Question and answer contract

The CLI accepts one plain-English question. Match supported phrases to a metric and extract allowed filters locally. If multiple intents match, ask for clarification. Validate the intent and filters before selecting a fixed query. Bind values separately and never execute user text. Show the metric, units, period or snapshot date, SQL, bound parameters, exclusions and relevant caveats. Ask for clarification on unsupported filters. Do not silently broaden a question or present a missing result as zero.

## Rules and independent checks

| ID | Rule | Hand-calculated expectation |
|---|---|---|
| REV-01 | Paid-only totals count normalized paid invoices. Net revenue adds signed refunds once. Pending, failed and void contribute zero. | USD 100 paid, −20 refunded and 50 pending yield 100 paid and 80 net. |
| FX-01 | Use USD 1, EUR 1.08 and GBP 1.27 per local unit. | EUR 100 and GBP 100 total USD 235. |
| MRR-01 | For active accounts use monthly USD list price × seats × (1 − discount_pct / 100). Starter 49, Pro 99, Enterprise 299. Annual billing charges ten months but does not change MRR. | Two annual Pro seats at 10% off yield USD 178.20 MRR. |
| DQ-01 | Count an exact duplicate once. | Two copies of one paid USD 40 invoice yield USD 40. |
| CHURN-01 | Compare distinct accounts within plan. | One churned and three retained Enterprise accounts yield 25%, regardless of repeated invoices. |
| ASK-01 | Decline requests outside available evidence. | A next-quarter forecast should return an unsupported response. |

## Decision log

**Review status.** The project owner approved A1–A3 and D1–D8 for the demo on 2026-12-27. Finance confirmation is separate. When a decision changes, record the date and rationale and link any replacement by ID.

### Architecture decisions

See the [data flow](../docs/architecture.md) for where these choices apply.

| ID | Approved choice | Alternative considered | Reason and trade-off |
|---|---|---|---|
| A1 | Run DuckDB locally | Hosted database | A 5,125-row export fits a local demo. Reviewers need no database credentials. Shared access remains out of scope. |
| A2 | Separate invoice and account views | One invoice table for every metric | Repeated invoices would overweight some accounts in average MRR. D5 defines the snapshot rule. Preserve both views as [volume grows](../docs/architecture.md#scaling-path). |
| A3 | Match intent offline with rules, validate filters and bind values to fixed SQL templates | Runtime language model | No API key or network required. Unsupported phrasing may need clarification. |

### Business and data decisions

The [ledger profile](../docs/discovery.md) explains how to reproduce the figures. D8 links to the human review that prompted the cutoff check.

| ID | Question for finance | Treatment | Evidence and consequence |
|---|---|---|---|
| D1 | Which source wins when statuses disagree? | **Approved.** [Normalize first](../docs/ai-session.md#duplicate-resolution-review), merge equivalent rows once and quarantine every version of unresolved IDs. Never infer recency from file order. | 16 IDs disagree after normalization. Setting them aside leaves up to USD 31,018.68 of 2024 paid revenue unresolved. |
| D2 | Are the supplied rates USD per local unit, and is discount already applied? | **Approved.** Multiply by [fixed USD rates](../data/fx_rates.csv). Use signed recorded amounts once. Apply discount only in list-based MRR. Sum exact decimals then round half up to cents. | Inverting FX shifts 2024 paid revenue by USD 3.09 million. [INV-104046](../docs/discovery.md#invoice-level-fx-check) illustrates why finance should confirm the direction. |
| D3 | Does a paid question include refunds? Which period owns them? | **Approved.** For ambiguous revenue questions show paid revenue, refunds as a positive amount and net recognized revenue. Count each signed refund once on its own invoice date. | Refunds reduce 2024 net revenue by USD 1.93 million. The ledger lacks links to original sales. |
| D4 | What date convention and reporting cutoff should apply? | **Approved.** Parse YYYY-MM-DD, YYYY/MM/DD, abbreviated English month + day + year, MM/DD/YYYY and DD-MM-YYYY. Preserve source values and display YYYY-MM-DD. Flag ambiguous and invalid dates. Exclude invalid dates from period metrics. Default to the full export and disclose future dates through 2027-07-23. Apply requested periods before ranking. | This convention yields zero pre-signup invoices. Reversing ambiguous dates yields 84. The export includes future invoices. |
| D5 | Is account_id stable? What establishes activity? | **Approved.** Use latest retained invoice by ID as a labeled proxy. Exclude unresolved latest ties from snapshots. Active means latest churn flag false regardless of payment. Average one MRR per active ID in its latest region. Avoid claims of current contractual MRR. | 973 of 977 repeated IDs change names. The latest snapshot prevents double counting but cannot resolve possible ID reuse. |
| D6 | Is churn a snapshot or a period rate? | **Approved.** Group by latest retained plan before any active-account filter. Divide churned IDs by IDs with known churn status. Show counts and snapshot prevalence. An empty denominator means unavailable. Decline period churn without event dates. | 333 IDs have conflicting churn flags. Without churn dates, the result measures prevalence, not exits during a period. |
| D7 | How should rankings, low CSAT and exposure be interpreted? | **Approved.** Rank by unrounded net USD descending, then account ID ascending. Flag latest CSAT ≤ 2 as low and missing as unknown. Report retained pending and failed counts and face values separately and combined. Disclose disputed amounts separately. | [Ledger checks](../docs/discovery.md#rankings-and-exposure) show a missing score at rank two. Missing due dates prevent aging claims. |
| D8 | Are dates final accounting dates? Which timezone governs period close? | **Approved.** Preserve date-only values as DATE. Never infer midnight, a zone from region, or a payment timestamp. Report by supplied invoice date pending confirmation. | Midnight UTC can shift January 1 into December 31 in US zones. [Three profiler runs matched](../docs/ai-session.md#reporting-cutoff-review). Upstream handling remains unknown. |

### FX reference contract

Read [fx_rates.csv](../data/fx_rates.csv) as one positive decimal rate per currency, in USD per local unit. USD must equal 1. Reject duplicate keys before joining so a lookup cannot multiply invoice rows. Left join on currency, flag missing rates and disclose affected invoice counts. Exclude unconverted amounts from USD totals. Never default to parity. Keep the original amount, currency and applied rate for reconciliation.

The brief permits fixed rates. If finance supplies daily history, use one table keyed by currency and effective date, then match each invoice to exactly one rate on its finance-approved conversion date. Retain the rate source and effective date. Agree on weekend and holiday handling before filling any gaps.

### Period boundaries

For 2024 use `invoice_date >= DATE '2024-01-01' AND invoice_date < DATE '2025-01-01'`. Include January 1 and December 31 of 2024 and exclude the adjacent days regardless of host timezone. Apply the same rule to refunds. Reject unexpected timestamps in date-only inputs instead of silently truncating them.

Future timestamp feeds require an explicit offset or confirmed source zone. Preserve the original value and normalize resolved instants to UTC. Derive the reporting date in the finance-approved zone using daylight-saving rules, such as America/New_York or America/Los_Angeles. Flag ambiguous or nonexistent local times without a resolving offset. For example, 2025-01-01 06:00 UTC is January 1 in New York and December 31 in Los Angeles. This example is illustrative. Neither zone has been selected for CloudNova.

### Observed input conventions

Trim and case-fold labels. Starter includes Start and Tier 1, Pro includes Professional and Tier 2, Enterprise includes ENT and Tier 3. Annual includes annually and yearly. Map complete, completed and success to paid, in_review and awaiting to pending, declined and error to failed, refund and charged_back to refunded, and cancelled and canceled to void. Preserve canonical values. Map yes/y/true/1 and no/n/false/0 explicitly. Preserve NA as a region.

Validate thousands separators, optional currency symbols or suffixes and signed decimals against currency. Flag unknown categories, bad amounts and inconsistent signs for the affected metric. Never impute a zero amount or false churn. Optional blanks do not remove valid invoices.

## Acceptance

These are **expected results**, derived from the independent [profiling script](../docs/profile_ledger.py) under the approved demo rules. These expectations were recorded before implementation. Reconcile 5,125 source rows to 4,984 retained invoices, 16 quarantined IDs and 3,803 account snapshots before comparing metrics.

| Stakeholder question | Expected answer for the supplied export |
|---|---|
| What was our total recognized revenue in USD for paid invoices in 2024? | Paid USD 32,655,352.37. Refunds USD 1,931,282.80. Net recognized revenue USD 30,724,069.57. |
| Which region has the highest average MRR per account? | APAC. USD 4,635,347.15 across 752 active IDs gives USD 6,164.03 per month. |
| How much have we given back in refunds? | USD 8,893,303.77 across 290 refunds. |
| What's the churn rate among Enterprise accounts vs Starter? | Snapshot prevalence. Enterprise 170/778 (21.85%), Starter 353/1,879 (18.79%). |
| List the top 5 accounts by revenue, and flag any with CSAT ≤ 2. | ACC-7509, ACC-1420, ACC-9946, ACC-1196, ACC-5211 in order. Second score unknown, no confirmed low scores. |
| How many invoices are stuck in pending/failed and what's the exposed $? | 498 pending plus 396 failed equals 894. USD 28,983,255.81 face value. |

### Evaluation and scope

After setup, target `python -m app` for the demo and `python -m unittest discover -s tests` for verification. Test the question through to its answer, inspect SQL and parameters and rerun the query. Compare displayed cents, counts and ordering with fixed expectations. Include paraphrases, the hand-calculated fixtures above, a conflicting pair, reversed input order, year boundaries and an attempted write. Report pass, fail or expected failure for each case.

**Known limitation to demonstrate.** Test whether every repeated account ID has one stable signup date. The check should fail for 976 of 977 recurring IDs. Report it as an expected data-quality failure, with the reason visible. A safe refusal to forecast is a separate passing behavior.

Prioritize revenue, MRR and churn. Add refunds, exposure and rankings within the timebox. Record any uncovered questions. Keep the demo local. Exclude cloud deployment, a web UI, unbounded SQL, identity repair and forecasting. Use query validation as the single hardening feature.
