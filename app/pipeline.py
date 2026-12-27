"""Build a fresh, in-memory DuckDB ledger. No source records leave the process."""
import json
from collections import defaultdict
from pathlib import Path

import duckdb

from .common.numbers import SYMBOLS, small_decimal
from .common.records import records
from .normalize import normalize

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "case-study/cloudnova_invoices.csv"
RATES = ROOT / "data/fx_rates.csv"
FIELDS = """invoice_id account_id account_name contact_email region industry plan
billing_cycle seats currency amount discount_pct status payment_method signup_date
invoice_date churned csat_score support_tickets""".split()


def load_rates(db, path):
    rates = {}
    for _, row in records(path, ["currency", "usd_rate"]):
        key = row["currency"].strip().upper()
        value = small_decimal(row["usd_rate"])
        if key in rates or key not in SYMBOLS.values() or value is None or value <= 0:
            raise ValueError("Expected unique currency keys and positive two-decimal rates")
        rates[key] = value
    if rates.get("USD") != 1:
        raise ValueError("USD rate must equal 1")
    db.execute("CREATE TABLE fx(currency VARCHAR PRIMARY KEY, usd_rate DECIMAL(5,2))")
    db.executemany("INSERT INTO fx VALUES (?, ?)", list(rates.items()))


def resolve_invoices(path):
    """Normalize all 19 fields before choosing a single version per invoice."""
    # Keep invalid tokens distinct in comparisons. Source-only fields never enter DuckDB
    # except the account name, used internally to detect identity conflicts.
    variants = defaultdict(dict)
    raw_keys = set()
    rejected = []
    count = 0
    for count, row in records(path, FIELDS):
        v = normalize(row)
        invoice, account = row["invoice_id"], row["account_id"]
        if not invoice.strip():
            rejected.append((invoice, account, v["invoice_date"], [count], "missing invoice ID"))
            continue
        raw_keys.add(tuple(row.values()))
        key = tuple(v[k] if v.get(k) is not None else ("raw", row[k]) for k in FIELDS)
        version, refs, _, _ = variants[invoice].setdefault(key, (v, [], account, row["account_name"]))
        refs.append(count)
        for flag in ("invoice_ambiguous", "signup_ambiguous"):
            version[flag] |= v[flag]

    if not count:
        raise ValueError("Empty invoice ledger")
    exact = count - len(rejected) - len(raw_keys)
    equivalent = len(raw_keys) - sum(map(len, variants.values()))
    clean = []
    for invoice, versions in variants.items():
        for v, refs, account, name in versions.values():
            if len(versions) > 1 or not account.strip():
                reason = "conflicting versions" if len(versions) > 1 else "missing account ID"
                rejected.append((invoice, account, v["invoice_date"], refs, reason))
                continue
            clean.append((invoice, account, name, refs, v["invoice_date"], v["signup_date"],
                          v["invoice_ambiguous"], v["signup_ambiguous"], v["status"], v["currency"],
                          v["amount"], v["plan"], v["billing_cycle"], v["seats"], v["discount_pct"],
                          v["region"], v["churned"], v["csat_score"], v["payment_method"]))
    return clean, rejected, (count, exact, equivalent)


def load_invoices(db, path):
    clean, rejected, stats = resolve_invoices(path)
    db.execute("CREATE TABLE audit AS SELECT ? AS raw_rows, ? AS exact_repeats, ? AS equivalent_repeats",
               stats)
    db.execute("""CREATE TABLE resolved(
        invoice_id VARCHAR PRIMARY KEY, account_id VARCHAR, account_name VARCHAR, source_rows INTEGER[],
        invoice_date DATE, signup_date DATE, invoice_ambiguous BOOLEAN, signup_ambiguous BOOLEAN,
        status VARCHAR, currency VARCHAR, amount_local DECIMAL(18,2), plan VARCHAR, billing_cycle VARCHAR,
        seats INTEGER, discount_pct DECIMAL(5,2), region VARCHAR, churned BOOLEAN,
        csat_score INTEGER, payment_method VARCHAR)""")
    db.execute("""CREATE TABLE quarantine(invoice_id VARCHAR, account_id VARCHAR,
        invoice_date DATE, source_rows INTEGER[], reason VARCHAR)""")
    for table, rows in (("resolved", clean), ("quarantine", rejected)):
        if rows:
            # Send columns in bulk. String conversion preserves decimal precision.
            marks = ", ".join("unnest(?::JSON::VARCHAR[])" for _ in rows[0])
            db.execute(f"INSERT INTO {table} SELECT {marks}",
                       [json.dumps(col, default=str) for col in zip(*rows)])


def build(ledger=LEDGER, rates=RATES, cutoff=None):
    db = duckdb.connect(":memory:")
    try:
        load_rates(db, Path(rates))
        load_invoices(db, Path(ledger))
        db.execute("""CREATE TABLE reporting AS SELECT coalesce(?::DATE, max(invoice_date)) AS cutoff
                      FROM (SELECT invoice_date FROM resolved UNION ALL SELECT invoice_date FROM quarantine)""",
                   [cutoff])
        db.execute(Path(__file__).with_name("models.sql").read_text())
        return db
    except Exception:
        db.close()
        raise
