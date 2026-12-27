"""A bounded question grammar. Only program-owned SELECTs reach DuckDB."""
import re
from dataclasses import dataclass
from datetime import date, timedelta

from .common.numbers import display
from .queries import statement

QUESTIONS = (
    "What was our total recognized revenue in USD for paid invoices in 2024?",
    "Which region has the highest average MRR per account?",
    "How much have we given back in refunds?",
    "What's the churn rate among Enterprise accounts vs Starter?",
    "List the top 5 accounts by revenue, and flag any with CSAT ≤ 2.",
    "How many invoices are stuck in pending/failed and what's the exposed $?",
)

# Full matches prevent an unsupported filter from silently disappearing.
PATTERNS = {
    "revenue": (r"(?:(?:total )?(?:paid |net )?(?:recogni[sz]ed )?revenue(?: in usd)?(?: for paid invoices)?"
                r"|how much (?:net )?revenue did we recogni[sz]e(?: in usd)?)"),
    "refunds": r"(?:total )?(?:refunds?|refund amount)|how much (?:have we given back in refunds|did we refund)",
    "mrr": (r"(?:(?:which|what) region (?:has|had) (?:the )?|region with (?:the )?)?"
            r"(?:highest |top )(?:average |avg )(?:mrr|monthly recurring revenue)"
            r"(?: per (?:active )?(?:account|customer))?(?: by region)?"),
    "churn": (r"(?:churn(?: rate)? (?:among|for|between) )?"
              r"(?:enterprise(?: accounts)? (?:vs|versus|and) starter"
              r"|starter(?: accounts)? (?:vs|versus|and) enterprise)"
              r"(?: accounts)?(?: churn(?: rate)?)?"),
    "ranking": (r"top (?:5|five) accounts by (?:net )?revenue"
                r"(?: and flag any with csat (?:≤|<=) ?2| with (?:low )?csat flags?)?"),
    "exposure": (r"(?:how many invoices are stuck in pending/failed and what is the exposed \$|"
                 r"(?:total )?(?:exposure|face value) (?:for|of) pending (?:and|or) failed invoices|"
                 r"pending(?:/| and )failed (?:invoice )?exposure)"),
}

NOTES = {
    "revenue": "Paid excludes refunds. Net subtracts refunds once, on their invoice dates.",
    "refunds": "Refunds are shown as a positive amount.",
    "mrr": "Estimated monthly USD per active ID. Active means latest churn flag is false.",
    "churn": "Snapshot prevalence by latest plan. No churn dates are available for period rates.",
    "ranking": "Lifetime net revenue per ID. Missing latest CSAT is unknown. Low means 2 or less.",
    "exposure": "Pending and failed face value. The ledger cannot establish overdue debt.",
}


class Unsupported(ValueError):
    """The question cannot safely be represented by a supported query."""


def translate(question):
    text = " ".join(question.casefold().replace("’", "'").replace("what's", "what is").split())
    text = text.rstrip("?.").replace(", and ", " and ")
    text = re.sub(r"^(?:please )?(?:what (?:was|is|were)|show me|show|list|compare) ", "", text)
    text = re.sub(r"^(?:our |the )", "", text)
    text = re.sub(r"^([12][0-9]{3}) (.+)$", r"\2 in \1", text)
    year = re.search(r"(?: in| for| during)? ([12][0-9]{3})$", text)
    if year:
        text = text[:year.start()]
    matches = [key for key, pattern in PATTERNS.items() if re.fullmatch(pattern, text)]
    if matches == ["churn"] and "churn" not in text:
        raise Unsupported("Do you want to compare Enterprise and Starter churn?")
    if matches == ["mrr"] and "region" not in text:
        raise Unsupported("Do you want the region with the highest average MRR?")
    if len(matches) != 1:
        raise Unsupported("Please ask about one supported metric. Run python -m app for examples.")
    key = matches[0]
    try:
        sql, params = statement(key, int(year[1]) if year else None)
    except ValueError as error:
        raise Unsupported(str(error)) from error
    return key, sql, params


@dataclass(frozen=True)
class Answer:
    sql: str
    params: tuple
    columns: tuple
    rows: list
    context: str

    def __str__(self):
        labels = {"churn_pct": "churn %", "avg_mrr_usd": "average MRR (USD/month)",
                  "multiple_names": "multiple names?"}
        lines = [" | ".join(labels.get(c, c.replace("_usd", " (USD)").replace("_", " "))
                            for c in self.columns)]
        lines.extend(" | ".join(map(display, row)) for row in self.rows)
        if not self.rows:
            lines.append("No matching records.")
        return "\n".join([*lines, self.context, "SQL", self.sql, f"Parameters {self.params}"])


def ask(db, question):
    key, sql, params = translate(question)
    result = db.execute(sql, params)
    columns = tuple(col[0] for col in result.description)
    rows = result.fetchall()
    return Answer(sql, params, columns, rows, context(db, key, params, rows))


def context(db, key, params, rows):
    cutoff, disputed, invalid, undated = db.execute("""
        SELECT cutoff, (SELECT count(DISTINCT invoice_id) FROM quarantine),
               (SELECT count(*) FROM invoices WHERE money_error IS NOT NULL),
               (SELECT count(*) FROM invoices WHERE invalid_invoice_date)
        FROM reporting""").fetchone()
    period = params[0][:4] if params else f"Full export through {cutoff}"
    notes = [f"{period}. {NOTES[key]}",
             f"Ledger-wide: {disputed} quarantined invoice IDs, {invalid} monetary errors, {undated} invalid dates."]
    if params:
        start, end = map(date.fromisoformat, params)
        first, last = db.execute("SELECT min(invoice_date), max(invoice_date) FROM invoices").fetchone()
        if first and first < end and last >= start:
            year_end = end - timedelta(days=1)
            if first > start or last < year_end:
                notes.insert(0, f"Partial year: ledger coverage for {period} is limited to "
                             f"{max(first, start)} through {min(last, year_end)}.")
    if key in ("mrr", "churn", "ranking"):
        names, stale, fallback, ties = db.execute("""
            SELECT count(*) FILTER (multiple_names), count(*) FILTER (stale),
                   count(*) FILTER (newer_quarantine), (SELECT count(*) FROM snapshot_ties)
            FROM accounts""").fetchone()
        notes.append(f"Snapshot: {names} IDs with multiple names, {stale} over 365 days old, "
                     f"{fallback} with newer disputed invoices, {ties} latest ties excluded.")
    if key not in ("mrr", "churn"):
        notes.append("Fixed FX as supplied. Rate direction requires finance confirmation.")
    if key == "exposure" and disputed:
        notes.append("Disputed amounts are excluded. See docs/discovery.md for the exposure range.")
    if key in ("revenue", "refunds", "exposure") and all(row[-1] is None for row in rows):
        notes.append("No matching financial data. Do not interpret missing values as zero.")
    return "\n".join(notes)
