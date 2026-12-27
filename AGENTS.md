# Instructions for the implementation agent

## Timebox and scope

> We would rather see a tight, well-specified, honestly-scoped 60-minute build than a sprawling unfinished platform.

The [assessment](case-study/Take-Home_%20FDE%20%28Data%2C%20ML%20%26%20AI%29.md.docx) allows about **one hour of active work across the whole exercise**. Count discovery, specification, coding, testing and documentation together. At 60 minutes, stop building and record what works, what remains unverified and what you would do next.

Before each phase or proposed addition, ask **which Track B requirement or evaluation criterion does this satisfy, and what is the smallest way to demonstrate it?** If the link is unclear, skip it. Reuse existing evidence and documents. Reopen a decision only when new evidence or owner feedback warrants it.

Prioritize correct revenue, MRR and churn answers with visible SQL, a one-command demo and reproducible checks. Reserve time for required submission materials before attempting any bonus work.

### When to include an example

Include an example only if it helps a reviewer understand a consequential decision, verify a result or assess a material risk. Otherwise, leave it out.

For example, [invoice INV-103655](docs/discovery.md#reconcile-the-invoice-count) appears as both paid and pending. Counting the paid row would add USD 24,750 to revenue without evidence that payment cleared. This explains why D1 quarantines both rows.

## Code organization

Keep one implementation of each application rule. Reuse helpers in `app/common/` for CSV validation, numeric parsing, formatting and calendar handling. Keep invoice mappings in `normalize.py`, financial definitions in `models.sql` and reporting templates in `queries.py`. Test shared rules directly. Keep discovery calculations independent so they can catch production mistakes.

## Decision authority

Use one Codex session. Work sequentially. Read [the specification](specs/specification.md) before editing code. It is the sole project contract for metrics, scope and acceptance checks.

| Decision | Owner | Action |
|---|---|---|
| Metric meaning, data exclusions, scope changes | Human project owner | Show the ambiguity and its effect on an answer. Obtain a decision before changing the affected behavior. |
| Module layout, parsing helpers, SQL structure | Codex | Choose the simplest testable implementation within the contract. |
| Failed check | Codex investigates | Report expected and actual results. Fix implementation errors. Escalate conflicting requirements before changing expectations. |

## Working sequence

1. Profile the export without modifying it. Record counts and patterns without copying contact details into logs.
2. Resolve material open decisions in the specification before implementing affected metrics. Keep unrelated work moving.
3. Write small fixtures with independently calculated expectations. Implement each rule once in the data model.
4. Add the question interface. Treat questions and model output as untrusted input. Restrict execution to approved read-only query shapes.
5. Run the demo and checks from a clean setup. Record exact commands, outcomes and remaining limits in the README and session record.

Keep secrets, personal context and raw session histories out of Git. Record only relevant prompts, decisions and evidence. Never claim an unrun check passed.
