# Revenue Intelligence Agent

CloudNova’s finance team can ask six questions about its invoice ledger in plain English. Each answer shows the reporting period, SQL, parameter values and data-quality warnings.

**Track B · Python + DuckDB · Runs offline after setup · No API key**

## What did CloudNova earn in 2024?

Under the supplied recognition rules, **net recognized revenue was USD 30,724,069.57**. The distinction between paid and net matters when finance reconciles refunds.

| 2024 ledger | USD |
|---|---:|
| Paid invoices | 32,655,352.37 |
| Less refunds | −1,931,282.80 |
| **Net recognized revenue** | **30,724,069.57** |

> [!IMPORTANT]
> **Confirm the exchange rate direction before using this figure for reporting.** The demo follows the [supplied rates](data/fx_rates.csv). Reversing them lowers 2024 **paid** revenue by USD 3.09 million. [Check the arithmetic on one invoice](docs/discovery.md#invoice-level-fx-check).

## Run the demo

From the repository root on macOS or Linux with Python 3.9+ installed, run the following commands. DuckDB is the only dependency.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m app
```

The last command runs all six questions. To inspect one answer or run the evaluation suite, use the same environment.

```sh
python -m app "What was our net revenue in 2024?"
python -m app "Which region has the highest average MRR per account?"
python -m unittest discover -s tests -v
```

**Expected result — 27 passes and one expected failure.** Of 977 recurring account IDs, 976 have conflicting signup dates. The stable-date assumption fails by design. A separate [regression test](tests/test_pipeline.py) verifies the observed counts. Treat monthly recurring revenue (MRR) and churn as [account-level estimates](docs/discovery.md#test-the-account-assumption).

## How I directed Codex

I used one coding agent to profile the export, then committed the [specification and expected answers](specs/specification.md#acceptance) before application code. I owned the business rules and scope. [Agent instructions](AGENTS.md) set the decision boundaries.

When Codex proposed two deduplication passes, I asked it to [compare three invoice pairs](docs/discovery.md#reconcile-the-invoice-count). We normalized first and compared once. That removed 109 extra copies and isolated 16 conflicting IDs, leaving 4,984 invoices. Reversing input order preserved the same IDs.

I also challenged how timezone conversion might shift January 1 revenue into December. All dates lacked timestamps, so we preserved calendar dates. [Three timezone runs](docs/ai-session.md#reporting-cutoff-review) produced identical profiles.

## Scope and trade-offs

The [local question matcher](app/agent.py) selects fixed [SQL templates](app/queries.py) and binds dates separately. This keeps calculations inspectable but limits phrasing. Revenue, refunds and pending/failed exposure accept a calendar year. The CLI flags years that extend beyond the observed invoice dates. Regional MRR, Enterprise versus Starter churn and top-five account rankings use the full export through July 23, 2027. Unsupported filters return a clarification with exit code 2.

## Future Enhancements Beyond the 60-Minute Timebox

For the 60-minute brief, I prioritized financial correctness, reproducible results and a clear record of how I directed AI. With another day, I’d start with the two finance checks below. The remaining enhancements depend on reporting needs, user feedback and data volume.

| Priority | Next step | Why it matters |
|---|---|---|
| First | Reconcile foreign invoices against finance-approved rates | Resolve the USD 3.09 million discrepancy in 2024 paid revenue. |
| First | Verify account IDs and subscription dates against customer records | Test whether the MRR and churn estimates reflect active subscriptions and cancellations. |
| Next | Apply historical rates by effective date | Reproduce conversions using the rate in force when each invoice was booked. |
| Next | Evaluate an LLM for intent classification against the same SQL templates | Support more phrasings while retaining query controls. |
| As volume grows | Benchmark incremental refreshes and partitioned storage | Reduce repeat processing when full reloads become slow. |
| As adoption grows | Evaluate S3 and Glue with Athena or Redshift based on query volume and cost. Include IAM access controls and monitoring. | Give more teams access to approved data and track query performance and spend. |

## Reviewer guide

| Review focus | Evidence |
|---|---|
| Original brief | [Assignment](case-study/Take-Home_%20FDE%20%28Data%2C%20ML%20%26%20AI%29.md.docx) · [Business rules](case-study/BUSINESS_CONTEXT.md.docx) · [Source CSV](case-study/cloudnova_invoices.csv) |
| Decisions and AI direction | [Decision log](specs/specification.md#decision-log) · [Curated session record](docs/ai-session.md) |
| Data flow | [Architecture diagram](docs/architecture.md) · [Pipeline](app/pipeline.py) · [Invoice and account views](app/models.sql) |
| Independent checks | [Sensitivity analysis](docs/discovery.md#business-rule-validation-and-sensitivity-analysis) · [Reproduce the profile](docs/discovery.md#reproduce) |
| Query guardrails | [Tests](tests/test_agent.py) replay the SQL, check each template for a single SELECT and verify that unsupported requests never execute. |
