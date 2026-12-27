# Revenue Intelligence Agent

CloudNova’s finance team wants to ask questions about revenue, subscriptions and churn in plain English. The offline CLI answers six types of questions and shows the executed SQL, bound values, reporting period and data-quality warnings.

**Track B · Python and DuckDB · No API key required**

## Run the demo

From the repository root with Python 3.9+ on macOS or Linux, run the following commands. DuckDB is the only external dependency.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m app
```

The demo runs all six stakeholder questions. To ask one question or run the checks, use the same environment.

```sh
python -m app "What was our net revenue in 2024?"
python -m app "Which region has the highest average MRR per account?"
python -m unittest discover -s tests -v
```

**Expected test result — 25 passes and one expected failure.** The six stakeholder questions appear separately in the test output. The expected failure checks whether each account ID has a single signup date. [976 of 977 recurring IDs have conflicting dates](docs/discovery.md#test-the-account-assumption), so interpret account metrics as estimates. A separate test fails normally if those counts change.

The [question matcher](app/agent.py) supports revenue, refunds, pending and failed exposure, the leading region by average MRR, Enterprise versus Starter churn and the top five accounts by revenue. Add one calendar year to revenue, refunds or exposure. Account questions use the full snapshot. Unsupported wording or filters prompt clarification and exit with code 2.

## Verification map

Run the test command above from the repository root. Each row points to the implementation and its independent expectation or test. The [evaluation record](docs/ai-session.md#evaluation) describes the clean setup run.

| What to verify | Implementation | Evidence |
|---|---|---|
| Six stakeholder answers and SQL replay | [Question matcher](app/agent.py) and [SQL templates](app/queries.py) | Compare the [expected answers](specs/specification.md#acceptance) with the six named cases in [QuestionTests](tests/test_agent.py). Each checks displayed values and reruns the SQL with its bound parameters. |
| Paraphrases and calendar filters | [Intent matching](app/agent.py) and [date boundaries](app/common/dates.py) | [QuestionTests](tests/test_agent.py) checks alternate wording, year binding and empty periods. |
| Production hardening | [Query guardrails](app/queries.py) | [Question tests](tests/test_agent.py) use DuckDB’s parser to verify a single SELECT per template. The matcher rejects mixed intents, unsupported filters and write requests before executing a question. Only validated date values are bound as parameters. |
| Invoice reconciliation and financial accuracy | [Pipeline](app/pipeline.py) and [reporting views](app/models.sql) | [PipelineTests and ExportTests](tests/test_pipeline.py) compare hand-calculated fixtures and [profiled totals](docs/discovery.md#reconcile-the-invoice-count), including 4,984 invoices and 3,803 snapshots. |
| Customer ranking and missing scores | [Ranking query](app/queries.py) | [Top-five check](tests/test_agent.py) verifies order and unknown CSAT. [Threshold fixture](tests/test_pipeline.py) tests a score of 2 and a revenue tie. |
| Input quality | [Shared functions](app/common/) | [SharedRulesTests](tests/test_common.py) checks CSV structure, calendar dates, currency markers and rounding. |
| Expected data-quality failure | [Account identity findings](docs/discovery.md#test-the-account-assumption) | In [ExportTests](tests/test_pipeline.py), `test_one_signup_date_per_account` is expected to fail. `test_signup_date_profile_matches_export` must pass. |

## Reviewer guide

For a quick overview, stay in this README for the [key findings](#what-the-data-revealed) and a [worked revenue example](#check-an-answer-in-30-seconds). For a closer look, choose a question below.

| Question | Where to look |
|---|---|
| What did CloudNova ask for? | [Original case study](#original-case-study) links to the assignment, business rules and source invoices. |
| Which findings can I reproduce? | [Discovery report](docs/discovery.md) reconciles the invoice counts, measures uncertainty and shows how to rerun the profile. |
| How should each metric work? | [Specification](specs/specification.md) defines the rules and acceptance checks. Its [decision log](specs/specification.md#decision-log) explains choices and trade-offs. |
| How does a question become an answer? | [Architecture diagram](docs/architecture.md) traces the path from the ledger and a user question to a SQL result. |
| What can the AI decide on its own? | [Agent instructions](AGENTS.md) define responsibilities, when to ask for human judgment and what to verify. |
| Where did human review change the design? | [AI session record](docs/ai-session.md) documents interventions, the resulting changes and the evidence behind them. |

## Engineering approach

I started with a question from finance. What would someone need to check before trusting a revenue figure? That led me to profile the ledger before choosing how to query it. I use one AI agent, Codex, to investigate and implement against a single specification. I own the business assumptions, architecture and acceptance criteria.

All 11 [design decisions](specs/specification.md#decision-log) are approved for the demo. The [acceptance criteria](specs/specification.md#acceptance) define how to check the implementation.

| Phase | Guiding question | Deliverable |
|---|---|---|
| 01 · Discover | Which data issues could change an answer? | Ledger profile and measured impacts |
| 02 · Specify | Which rules and assumptions will govern each metric? | Specification, decision log and acceptance cases |
| 03 · Engineer | How do we count each invoice and account once? | Cleaning pipeline and reporting views |
| 04 · Integrate | How can finance inspect the query behind an answer? | Natural-language interface that shows the SQL |
| 05 · Validate | Do results match independent calculations? | Runnable checks, including a documented expected failure |
| 06 · Harden | What should happen when a request falls outside the allowed queries? | Input validation and read-only query controls |
| 07 · Review | Can someone else reproduce the results and explain the limits? | Single-command demo, setup guide and known limitations |

## What the data revealed

Three findings affect how finance should read the results.

- **Duplicates.** [Human review of three invoice pairs](docs/ai-session.md#duplicate-resolution-review) led to one comparison after normalization. It removes 109 extra copies and leaves 16 disputed IDs for quarantine.
- **Revenue.** Reversing the exchange rate convention changes 2024 paid revenue by **USD 3.09 million**. The demo specification uses the [supplied fixed rates](data/fx_rates.csv). [Check one invoice](docs/discovery.md#invoice-level-fx-check) or see [when daily rates would be needed](specs/specification.md#fx-reference-contract).
- **Customer metrics.** Of 977 recurring account IDs, 973 appear under multiple names. All 200 names also span multiple IDs. [Compare three definitions of activity](docs/discovery.md#how-much-does-the-activity-rule-matter) before interpreting estimated MRR.

> [!IMPORTANT]
> **Could a January 1 invoice end up in last year’s revenue?**
>
> I asked Codex to check a gap in the initial date review. Assigning midnight UTC to January 1 would move the invoice to December 31 in both New York and Los Angeles.
>
> **Design decision.** All 10,250 date fields contain calendar dates only. The approved rule preserves each date as supplied, without assigning a time or timezone.
>
> **Verification.** The profiler produced identical output in UTC, New York and Los Angeles. Finance still needs to confirm how the source systems determined the booking date.
>
> [Review the intervention and reproduce the check](docs/ai-session.md#reporting-cutoff-review) · [Read the cutoff rule](specs/specification.md#period-boundaries)

## Check an answer in 30 seconds

**What was net recognized revenue in 2024?** This three-invoice example uses fictional amounts so you can check the arithmetic by hand.

| Invoice | Status | Amount | USD contribution |
|---|---|---:|---:|
| A | Paid | EUR 100 | 108 |
| B | Refunded | USD −20 | −20 |
| C | Pending | USD 50 | 0 |

**Expected answer — USD 88.** Multiply 100 by 1.08, subtract 20 once and exclude the pending invoice. If finance asks for paid invoices only, the answer is USD 108. The distinction matters whenever a period includes refunds.

## How the design earns trust

- **One implementation agent.** Codex works sequentially from the same brief. The [session record](docs/ai-session.md) tracks decisions and work completed.
- **One authoritative specification.** The [metric definitions and checks](specs/specification.md) govern implementation and tests.
- **Explicit decision boundaries.** The human owner decides business meaning and scope. [Agent instructions](AGENTS.md) define when Codex must stop for clarification.
- **Independently verifiable results.** Reviewers can rerun the displayed query and compare it with a hand-calculated fixture. The two checks catch different mistakes.

## Design and trade-offs

The [architecture diagram](docs/architecture.md) shows how a question reaches the invoice data. DuckDB runs locally. Offline intent matching selects parameterized SQL without an API key, at the cost of narrower language coverage. The [scaling path](docs/architecture.md#scaling-path) explains when to change storage, refresh strategy or query infrastructure while preserving the two reporting views.

Before relying on account comparisons, review the identity assumptions in the specification. With another day, validate those assumptions against a finance-approved sample and expand coverage for ambiguous questions.

## Original case study

1. [Read the assignment (Word)](case-study/Take-Home_%20FDE%20%28Data%2C%20ML%20%26%20AI%29.md.docx) for the original question, constraints and evaluation criteria.
2. [Review CloudNova’s business context (Word)](case-study/BUSINESS_CONTEXT.md.docx) for pricing, revenue rules and stakeholder questions.
3. [Inspect the invoice ledger (CSV)](case-study/cloudnova_invoices.csv) for the 5,125 source rows.

These are the three files as supplied. The [solution specification](specs/specification.md) records how this project interprets the brief.
