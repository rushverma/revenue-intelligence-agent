"""Canonical attributes for invoice comparison and reporting."""
from .common.dates import parse_date
from .common.numbers import SYMBOLS, bounded_integer, local_amount, small_decimal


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
    "currency": labels({v: [] for v in SYMBOLS.values()}),
}


def normalize(row):
    values = {k: mapping.get(row[k].strip().casefold()) for k, mapping in LABELS.items()}
    values["seats"] = bounded_integer(row["seats"], 1, 2147483647)
    values["csat_score"] = bounded_integer(row["csat_score"], 1, 5)
    pct = small_decimal(row["discount_pct"])
    values["discount_pct"] = pct if pct is not None and pct <= 100 else None
    values["amount"] = local_amount(row["amount"], values["currency"])
    for key in ("invoice", "signup"):
        values[key + "_date"], values[key + "_ambiguous"] = parse_date(row[key + "_date"])
    return values
