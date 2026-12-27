# Local architecture design

[Architecture decisions A1–A3](../specs/specification.md#architecture-decisions) explain the database, reporting views and query controls.

~~~mermaid
flowchart LR
  A[Invoice CSV] --> B[Raw rows]
  B --> C[Clean invoices]
  C --> D[Invoice and account views]
  Q[Question] --> I[Offline intent matching]
  I --> V{Valid metric and filters?}
  V -->|Yes| S[Parameterized SQL]
  V -->|No| F[Clarify or decline]
  S --> E[Read-only DuckDB query]
  D --> E
  E --> R[Answer, SQL and exclusions]
~~~

Raw rows, clean invoices and reporting views are logical layers in one local database. Invoice totals and account comparisons use different views so repeated invoices cannot give an account extra weight.

For “paid revenue in 2024”, local rules select the paid revenue template and extract the year. The application binds the date range as values. SQL calculates the total. Unrecognized filters or conflicting intents trigger clarification before execution.

## Where to change a rule

| Responsibility | Implementation |
|---|---|
| CSV structure, numeric validation, rounding and date handling | [Shared functions](../app/common/) |
| Invoice aliases and field normalization | [normalize.py](../app/normalize.py) |
| Duplicate resolution, quarantine and loading | [pipeline.py](../app/pipeline.py) |
| FX, signed revenue and account snapshots | [models.sql](../app/models.sql) |
| Question matching and answer context | [agent.py](../app/agent.py) |
| Approved SELECT templates and period binding | [queries.py](../app/queries.py) |

The discovery profiler calculates reference results independently. Sharing the application’s calculations there would make the same mistake harder to detect.

## Scaling path

Keep two stable interfaces for query templates. The invoice view exposes one row per resolved invoice for revenue. The account view exposes at most one row per account at the reporting cutoff for MRR and churn. A customer with twelve invoices contributes twelve transactions but only one observation to average MRR.

The one-hour demo uses local DuckDB. These are future options, each tied to a measured constraint.

| Trigger | Next step | Correctness check |
|---|---|---|
| CSV parsing dominates repeated runs | Persist cleaned invoices as Parquet, partitioned by invoice year if date filters benefit. Keep the same view names and columns. | Reconcile invoice IDs and exact USD totals across partitions. Resolve duplicates across the full ledger before partitioning. |
| Refreshes miss the reporting deadline | With a reliable change feed, update changed invoices and rebuild affected account snapshots from their full history. Until then, reconcile full exports. | Compare incremental results with a full rebuild after a late refund or corrected invoice. |
| Concurrent users exceed local capacity | Move the two views to a shared SQL warehouse. Adapt engine-specific SQL and parameter binding behind the same question interface. | Replay the acceptance cases and compare counts, decimal totals and cutoff dates before switching over. |

## Customer identity

**Demo (D5).** Report by `account_id`. The [ledger profile](discovery.md#test-the-account-assumption) shows that 973 recurring IDs have multiple names and all 200 names span multiple IDs. A generated key cannot tell which accounts belong together. Combining an ID with a name could split one customer after a rename.

**Production recommendation.** Ask the source owners to validate the stability of their identifiers. If confirmed, use `(source_system, source_customer_id)` to identify each source record. Map those records to a stable `customer_id` in a customer dimension using a business-approved mapping. Preserve effective dates if account ownership changes. Before reporting customer totals, verify that each invoice maps to at most one customer on its invoice date and flag missing or conflicting mappings. The export lacks both source fields, so the demo adds no identity tables.
