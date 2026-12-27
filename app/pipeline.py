"""Build a fresh, in-memory DuckDB ledger. No source records leave the process."""
import csv
import json
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "case-study/cloudnova_invoices.csv"
RATES = ROOT / "data/fx_rates.csv"
FIELDS = """invoice_id account_id account_name contact_email region industry plan
billing_cycle seats currency amount discount_pct status payment_method signup_date
invoice_date churned csat_score support_tickets""".split()


def labels(groups):
    return {token.casefold(): value for value, names in groups.items()
            for token in [str(value), *names]}


LABELS = {
    "plan": labels({"Starter": ["start", "tier 1"], "Pro": ["professional", "tier 2"],
                    "Enterprise": ["ent", "tier 3"]}),
    "status": labels({"paid": ["complete", "completed", "success"],
                      "pending": ["in_review", "awaiting"], "failed": ["declined", "error"],
                      "refunded": ["refund", "charged_back"], "void": ["cancelled", "canceled"]}),
    "billing_cycle": labels({"monthly": [], "annual": ["annually", "yearly"]}),
    "payment_method": labels({"credit_card": ["credit card"], "ach": [],
                              "wire": ["wire transfer"], "invoice": []}),
    "churned": labels({True: ["yes", "y", "1"], False: ["no", "n", "0"]}),
    "region": labels({v: [] for v in ("NA", "APAC", "EMEA", "LATAM")}),
    "currency": labels({v: [] for v in ("USD", "EUR", "GBP")}),
}
MONEY = re.compile(r"([$€£]?)(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(?:\s+([A-Z]{3}))?")
SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}


def records(path, fields):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != sorted(fields):
            raise ValueError(f"{path.name}: expected columns {', '.join(fields)}")
        for number, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"{path.name}: malformed record {number}")
            yield number, row


def calendar(raw):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%b %d %Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            value = datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
        ambiguous = fmt in ("%m/%d/%Y", "%d-%m-%Y") and value.day <= 12 and value.day != value.month
        return value, ambiguous
    return None, False


def normalize(row):
    values = {k: mapping.get(row[k].strip().casefold()) for k, mapping in LABELS.items()}
    for key, lower, upper in (("seats", 1, 2147483647), ("csat_score", 1, 5)):
        token = row[key].strip()
        number = int(token) if re.fullmatch(r"\d{1,10}", token) else None
        values[key] = number if number is not None and lower <= number <= upper else None
    pct = row["discount_pct"].strip()
    values["discount_pct"] = (Decimal(pct) if re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?", pct)
                              and Decimal(pct) <= 100 else None)
    values["amount"] = None
    match = MONEY.fullmatch(row["amount"].strip().upper())
    if match:
        symbol, number, suffix = match.groups()
        value = Decimal(number.replace(",", ""))
        if (abs(value) < 10**16 and (not symbol or SYMBOLS[symbol] == values["currency"])
                and (not suffix or suffix == values["currency"])):
            values["amount"] = value
    for key in ("invoice", "signup"):
        values[key + "_date"], values[key + "_ambiguous"] = calendar(row[key + "_date"])
    return values


def load_rates(db, path):
    rates = {}
    for _, row in records(path, ["currency", "usd_rate"]):
        key, value = row["currency"], row["usd_rate"]
        if (key in rates or key not in SYMBOLS.values() or
                not re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?", value) or Decimal(value) <= 0):
            raise ValueError("Expected unique currency keys and positive two-decimal rates")
        rates[key] = Decimal(value)
    if rates.get("USD") != 1:
        raise ValueError("USD rate must equal 1")
    db.execute("CREATE TABLE fx(currency VARCHAR PRIMARY KEY, usd_rate DECIMAL(5,2))")
    db.executemany("INSERT INTO fx VALUES (?, ?)", list(rates.items()))


def load_invoices(db, path):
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
    db.execute("CREATE TABLE audit AS SELECT ? AS raw_rows, ? AS exact_repeats, ? AS equivalent_repeats",
               [count, exact, equivalent])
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
