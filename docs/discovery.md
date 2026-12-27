# Can finance trust this ledger?

**Invoice totals are reproducible under stated assumptions. Account history needs validation.** The largest measured revenue sensitivity is FX direction. The biggest risk to account metrics is that one ID may represent several customers.

This is a discovery snapshot, separate from the [approved demo decisions](../specs/specification.md#decision-log). Figures below use the supplied rates, quarantine contradictions and include the full export unless a year is named. They are diagnostic comparisons, not signed-off financials.

## Business rule validation and sensitivity analysis

| Decision | What changed in the check | Result |
|---|---|---|
| D1 · Duplicates | Reverse the input order | Identical sets of 4,984 retained and 16 quarantined invoice IDs. |
| D2 · FX | Divide by the supplied rates instead of multiplying | 2024 paid revenue falls by USD 3,089,922.98. |
| D4 · Dates | Reverse ambiguous day and month values | Invoices preceding signup rise from 0 to 84. |
| D5 · MRR | Compare three [activity rules](#how-much-does-the-activity-rule-matter) | APAC leads under all three. Its mean ranges from USD 6,164.03 to USD 6,352.71. |
| D6 · Account history | Exclude IDs with changing plans or churn flags | Enterprise still exceeds Starter, 21.33% versus 17.48%. |
| D6 · Recency | Restrict the snapshot to IDs whose latest retained invoice is at most 365 days before July 23, 2027 | Enterprise falls slightly below Starter, 10/57 (17.54%) versus 20/112 (17.86%). |
| D8 · Timezones | Run the profiler in UTC, New York and Los Angeles | All three outputs match byte for byte. |

**How to read the churn result.** Across the full snapshot, Enterprise has a higher share of churn flags than Starter (21.85% versus 18.79%). The small recent subset reverses that ordering. Invoice recency tells us when an ID was billed, not when it churned. These figures cannot establish a churn trend or a causal effect of plan choice.

[Reproduce these checks](#reproduce) with the original export.

## Reconcile the invoice count

| Stage | Rows remaining |
|---|---:|
| Preserve the export and validate 19 columns | 5,125 |
| Normalize known values without dropping rows | 5,125 |
| Collapse 109 equivalent copies in one pass | 5,016 |
| Quarantine 32 rows across 16 disputed IDs | 4,984 |

The 109 extra copies comprise 82 exact repeats and 27 equivalent status spellings. These are diagnostic counts. The [D1 review](ai-session.md#duplicate-resolution-review) explains why one comparison handles both.

| Invoice | CSV lines | Source statuses | Expected result |
|---|---|---|---|
| INV-104161 | 863, 3564 | `paid` / `paid` | All 19 fields match. Count USD 44,100 once. |
| INV-102032 | 2366, 4295 | `paid` / `PAID` | All fields match after normalization. Count USD 2,450 once. |
| INV-103655 | 2443, 3589 | `Paid` / `PENDING` | Status still differs. Quarantine both rows and disclose USD 24,750 of uncertain paid revenue. |

CSV lines count the header as line 1. Subtract one for the specification’s data record number.

There are 5,000 distinct invoice IDs. All 43 nonidentical pairs differ only in status. The brief warned of amount differences, but none occurred within an ID. After normalization, paid competes with pending (7), void (5), failed (2) or refunded (2). Both disputed refunds have negative amounts even on the paid version. No source priority or update timestamp establishes a winner. Taking the first row would make the result depend on file order.

Three disputed 2024 invoices could add USD 5,773.68, 24,750.00 and 495.00 to paid revenue. **USD 31,018.68** is the maximum combined uplift, not an estimate of missing revenue.

## Check the money

For 2024, sum the recorded paid amounts separately before converting.

| Currency | Paid in local units | USD multiplier |
|---|---:|---:|
| USD | 20,129,046.85 | 1.00 |
| EUR | 6,515,401.44 | 1.08 |
| GBP | 4,322,576.35 | 1.27 |

Multiplying and summing yields USD 32,655,352.3697. Adding signed refunds of −1,931,282.8014 gives USD 30,724,069.5683. Round only at display. A finance user asking for “recognized revenue for paid invoices” could mean either **USD 32,655,352.37 paid** or **USD 30,724,069.57 net**. Show both with explicit labels when unclear.

### Invoice-level FX check

[Invoice INV-104046](../case-study/cloudnova_invoices.csv) on CSV line 1806 is a paid monthly Starter invoice dated March 2, 2024. Ten seats at USD 49 less 10% imply USD 441.00. The recorded amount is EUR 476.28.

| Calculation | Result | Interpretation |
|---|---:|---|
| EUR 476.28 × 1.08 | USD 514.38 | D2 uses the supplied rate and applies no second discount. |
| EUR 476.28 ÷ 1.08 | USD 441.00 | Matches the discounted list price. This is a diagnostic comparison only. |

The USD 73.38 difference warrants a source check before finance relies on these totals.

**FX discrepancy.** Reconstruct discounted USD list price from plan, seats and cycle, using ten months for annual billing. For all 1,520 retained EUR/GBP invoices, the absolute local amount is within one local unit of that USD price *multiplied* by the stated rate. None matches division within that tolerance. This suggests the export may already have applied the rate in the opposite direction. It does not prove how the source was generated. Dividing instead at reporting time gives USD 29,565,429.39 paid and USD 27,793,767.37 net for 2024. The paid difference is **USD 3,089,922.98**. Confirm with a source invoice before using for financial reporting.

All 1,500 discounted invoices fit the discounted calculation within one local unit. Applying a second discount would understate receipts. The tolerance allows for 499 whole-number strings across the retained data. All explicit currency markers agree with the currency column. All 290 retained refunds are negative. No original-invoice link or refund event date supports reallocating them to earlier periods.

## Test the account assumption

The export has 3,815 account IDs. Twelve disappear with disputed invoices. Of the remaining 3,803 IDs, 977 occur more than once.

| Field that changes within a repeated ID | IDs affected |
|---|---:|
| Parsed signup date | 976 |
| Account name | 973 |
| Seats | 850 |
| CSAT, including blanks | 779 |
| Region | 772 |
| Plan | 642 |
| Churn flag | 333 |

The data dictionary identifies `account_id` as the customer account key. There is no separate customer or subscription ID. All 200 names in the retained ledger appear under multiple IDs. Splitting on name changes or merging by name could both miscount customers.

For example, `ACC-1822` appears as Wonka Group on a paid EMEA invoice in 2022 and Dunder Co on a void LATAM invoice in 2025. The latest row says non-churned and implies USD 9,900 monthly. The ledger cannot distinguish a rename, a reassignment or a source error.

### How much does the activity rule matter?

| Latest retained record per ID | Eligible IDs across all regions | Leading region | Mean monthly USD in that region |
|---|---:|---|---:|
| Non-churned (D5) | 3,054 | APAC | 6,164.03 |
| Non-churned, excluding void and refunded | 2,624 | APAC | 6,352.71 |
| Non-churned and paid | 2,085 | APAC | 6,280.32 |

APAC leads in all three scenarios. Its average depends on the activity rule. Of the 3,054 IDs in D5, 2,854 have no invoice within 365 days of July 23, 2027, and 770 have no retained paid invoice. These groups overlap. The age check is a warning, not a cancellation rule.

One ID, `ACC-7555`, has a newer disputed invoice. Quarantining it leaves a 2024 APAC record in place of a disputed 2025 North America record. Flag the fallback so the older record is visible.

**What finance would need to confirm.** Request a mapping from source accounts to stable customer and subscription IDs, plus subscription status, service periods and cancellation or reactivation dates. Until then, interpret MRR as an estimate per account ID. The ledger cannot establish current entitlement.

### Other snapshot findings

- Latest invoice per ID, no latest-date ties. Enterprise has 170 churn flags among 778 IDs (21.85%). Starter has 353 among 1,879 (18.79%). There are no churn event dates to calculate period churn. As a sensitivity check, excluding IDs with changes in either plan or churn flag leaves Enterprise at 128/600 (21.33%) and Starter at 271/1,550 (17.48%). The ordering holds, but the restricted sample may omit real plan changes. Keep the full snapshot for D6.

## Dates and missing values

Invoice dates run from 2021-01-19 to 2027-07-23. As of 2026-12-27, 67 retained invoices are future-dated and 65 are latest records. Label a full-export snapshot with its cutoff. A request for “today” requires filtering before selecting the latest record.

Year-first dates and English month names parse directly. Short slash dates interpreted month-first and short dashed dates day-first yield zero invoices before signup. Reversing every ambiguous date in both columns yields 84. Among raw rows, 575 invoice dates (493 slash and 82 dash) and 596 signup dates admit two different readings. Reversal changes 17 latest selections and raises APAC average MRR to USD 6,229.70. Year totals are unaffected. These checks support a convention but cannot resolve individual ambiguous dates.

Raw blanks include payment method (637), CSAT (623), industry (422) and email (292). Another 142 emails contain an _at_ placeholder. Preserve missing values. Contact details are unnecessary for these questions. Treat the 1,288 literal NA regions as North America. A default CSV null parser can silently drop them.

## Could timezone conversion change the revenue year?

All 5,125 invoice dates and 5,125 signup dates parse as calendar dates alone. No time, UTC offset or zone survives in the export. Before deduplication, 17 invoice rows fall on January 1 and 16 on December 31 across all years. These are boundary checks, not evidence of misclassification.

Preserve the printed date. Assigning midnight UTC to January 1 would move it to December 31 in both New York and Los Angeles. We cannot reconstruct an event instant or verify upstream conversions. Ask finance whether these are booked dates or truncated event times and which timezone governs closing. Invoice date is the available reporting proxy. Payment settlement dates are absent.

## Rankings and exposure

Across the full retained export, 3,417 paid, 498 pending, 396 failed, 383 void and 290 refunded invoices sum to 4,984. Refunds total USD 8,893,303.77.

### Which high-revenue accounts need attention?

| Account ID | Net revenue (USD) | Latest CSAT | Distinct names |
|---|---:|---:|---:|
| ACC-7509 | 1,210,592.75 | 4 | 3 |
| ACC-1420 | 1,208,092.75 | Unknown | 2 |
| ACC-9946 | 1,205,642.75 | 4 | 1 |
| ACC-1196 | 1,107,352.84 | 3 | 2 |
| ACC-5211 | 1,085,078.48 | 5 | 1 |

No known score is at or below 2. The second account needs follow-up because its latest score is missing. Three IDs span multiple names, so these rankings describe account IDs rather than verified individual customers.

None of the 16 disputed invoices belongs to a top-five ID. Even the highest possible net revenue for an affected ID across the observed status choices is USD 136,031.40, well below fifth place.

### How much is exposed?

| Status | Invoices | Face value (USD) |
|---|---:|---:|
| Pending | 498 | 15,825,603.53 |
| Failed | 396 | 13,157,652.28 |
| **Total** | **894** | **28,983,255.81** |

Nine quarantined invoices could add up to USD 158,059.80 if their pending or failed statuses are confirmed. The total excludes them. Without payment terms, due dates or collection history, the ledger cannot establish overdue balances or expected losses.

## Reproduce

From the repository root, use Python 3.10+ with the [original ledger](../case-study/cloudnova_invoices.csv). The script checks the file checksum and uses only the standard library. Run on macOS or Linux with the three timezone definitions installed. The flag runs all checks in each timezone and compares the outputs. No model, credentials or database are required.

```sh
python3 -X utf8 docs/profile_ledger.py case-study/cloudnova_invoices.csv --verify-timezones
```

The script is a one-export diagnostic. Keep application code independent so its outputs can be checked against these figures. The hand-calculated examples in the specification remain separate tests.
