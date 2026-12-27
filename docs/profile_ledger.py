"""Read-only discovery for the supplied CloudNova export. No contact data printed."""
import csv
import hashlib
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
from statistics import mean

if sys.argv[2:] == ["--verify-timezones"]:
    outputs = []
    for zone in ("UTC", "America/New_York", "America/Los_Angeles"):
        outputs.append(subprocess.check_output(
            [sys.executable, "-X", "utf8", __file__, sys.argv[1]],
            env=dict(os.environ, TZ=zone),
        ))
    if len(set(outputs)) != 1:
        sys.exit("D8 failed: profiler output differs by timezone")
    print(outputs[0].decode("utf-8"), end="")
    print("D8: identical output in UTC, New York and Los Angeles")
    sys.exit(0)

path = Path(sys.argv[1])
digest = hashlib.sha256(path.read_bytes()).hexdigest()
print("SHA256", digest)
if digest != "f542bc1f8193ab367e0a009a7afe56620335ce23b5817f5edc0ed4f896c89d84":
    sys.exit("Different export. Review observed formats and mappings before profiling.")
with path.open(encoding="utf-8-sig", newline="") as f:
    raw = list(csv.DictReader(f))
print("rows, columns", len(raw), len(raw[0]))
print("blanks", Counter(k for r in raw for k, v in r.items() if not v.strip()))
print("email placeholders", sum("_at_" in r["contact_email"] for r in raw))
print("NA region", sum(r["region"] == "NA" for r in raw))
for key in ("plan", "status", "billing_cycle", "churned", "payment_method", "currency"):
    print(key, Counter(r[key].strip().lower() for r in raw))


def groups(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[row[key]].append(row)
    return result


def parse_date(value, swap=False):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%b %d %Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            d = datetime.strptime(value, fmt).date()
        except ValueError:
            continue
        ambiguous = fmt.startswith(("%m", "%d")) and d.day <= 12 and d.day != d.month
        if swap and ambiguous:
            d = d.replace(month=d.day, day=d.month)
        return d, ambiguous
    raise ValueError(value)


def aliases(mapping, value):
    return next(k for k, names in mapping.items() if value.strip().lower() in names.split())


plans = {"Starter": "starter 1 start", "Pro": "pro professional 2", "Enterprise": "enterprise ent 3"}
status = {"paid": "paid complete completed success", "pending": "pending in_review awaiting",
          "failed": "failed declined error", "void": "void cancelled canceled",
          "refunded": "refund refunded charged_back"}
fx = {"USD": D(1), "EUR": D("1.08"), "GBP": D("1.27")}
# Status is the only field that differs within an ID in this exact export.
# Compare all source columns, normalizing that field before removing repeats.
def resolve(rows):
    variants = defaultdict(set)
    for row in rows:
        normalized = dict(row, status=aliases(status, row["status"]))
        variants[row["invoice_id"]].add(tuple(normalized.values()))
    return ({k for k, v in variants.items() if len(v) == 1},
            {k for k, v in variants.items() if len(v) > 1})


forward = resolve(raw)
if forward != resolve(reversed(raw)):
    sys.exit("D1 failed: input order changed retained or quarantined IDs")
print("D1: same retained and quarantined IDs in reverse order", *map(len, forward))
unique = list({tuple(r.values()): r.copy() for r in raw}.values())
invoices = groups(unique, "invoice_id")
print("distinct rows, invoice multiplicities", len(unique), Counter(map(len, invoices.values())))
print("conflict fields", Counter(tuple(k for k in rs[0] if len(groups(rs, k)) > 1)
                                 for rs in invoices.values() if len(rs) > 1))
for key in ("signup_date", "invoice_date"):
    dates = [parse_date(r[key]) for r in raw]
    print(key, "date-only", len(dates), "Jan 1", sum((d.month, d.day) == (1, 1) for d, _ in dates),
          "Dec 31", sum((d.month, d.day) == (12, 31) for d, _ in dates))
    print(key, min(dates)[0], max(dates)[0], "ambiguous", sum(a for _, a in dates))
for r in unique:
    r["date"], r["ambiguous"] = parse_date(r["invoice_date"])
    r["tier"] = aliases(plans, r["plan"].lower().strip().replace("tier ", ""))
    r["state"] = aliases(status, r["status"])
    r["lost"] = r["churned"].lower() in ("yes", "true", "1", "y")
    r["mrr"] = ({"Starter": 49, "Pro": 99, "Enterprise": 299}[r["tier"]]
                * int(r["seats"]) * (1 - D(r["discount_pct"]) / 100))
    r["expected"] = r["mrr"] * (1 if r["billing_cycle"].lower() == "monthly" else 10)
    marker = re.sub(r"[-.,0-9 ]", "", r["amount"])
    assert marker in ("", r["currency"], {"USD": "$", "EUR": "€", "GBP": "£"}[r["currency"]])
    r["amount_num"] = D(re.sub(r"[^0-9.\-]", "", r["amount"]))
    r["usd"] = r["amount_num"] * fx[r["currency"]]
    r["net"] = r["usd"] if r["state"] in ("paid", "refunded") else D(0)

base = [rs[0] for rs in invoices.values() if len(groups(rs, "state")) == 1]
conflicts = [rs for rs in invoices.values() if len(groups(rs, "state")) > 1]
if forward != ({r["invoice_id"] for r in base}, {rs[0]["invoice_id"] for rs in conflicts}):
    sys.exit("D1 failed: normalization-first check disagrees with discovery totals")
print("conflict status pairs", Counter(tuple(sorted(r["state"] for r in rs)) for rs in conflicts))
print("sign mismatches in conflicts", [(r["state"], r["amount_num"]) for rs in conflicts for r in rs if (r["amount_num"] < 0) != (r["state"] == "refunded")])
print("after 2026-12-27",sum(str(r["date"]) > "2026-12-27" for r in base))
print("base", len(base), Counter(r["state"] for r in base))
print("sign exceptions", sum((r["amount_num"] < 0) != (r["state"] == "refunded") for r in base))
print("pre-signup", sum(r["date"] < parse_date(r["signup_date"])[0] for r in base))
for currency, rows in groups(base, "currency").items():
    print(currency, len(rows), "within 1 local unit of price x FX, price / FX",
          *[sum(abs(abs(r["amount_num"]) - r["expected"] * factor) <= 1 for r in rows)
            for factor in (fx[currency], 1 / fx[currency])])
for year in (2024, None):
    subset = [r for r in base if year is None or r["date"].year == year]
    print(year, "status totals", {k: sum(r["usd"] for r in rows) for k, rows in groups(subset, "state").items()})
    print("net", sum(r["net"] for r in subset), "divide scenario",
          sum(r["amount_num"] / fx[r["currency"]] if r["state"] in ("paid", "refunded") else D(0) for r in subset))
    choices = [[r["net"] for r in rs] for rs in conflicts if year is None or rs[0]["date"].year == year]
    print("conflicting IDs, incremental range", len(choices), sum(map(min, choices)), sum(map(max, choices)))

accounts = groups(base, "account_id")
print("accounts, repeated", len(accounts), sum(len(rs) > 1 for rs in accounts.values()))
print("varying fields", {k: sum(len(groups(rs, k)) > 1 for rs in accounts.values())
                         for k in ("account_name", "tier", "region", "lost", "seats", "csat_score")})
for r in base:
    r["flipped"] = parse_date(r["invoice_date"], True)[0]
for swap in (False, True):
    snapshot = []
    ties = 0
    for rows in accounts.values():
        dated = groups(rows, "date" if not swap else "flipped")
        latest = dated[max(dated)]
        ties += len(latest) > 1
        snapshot.append(max(latest, key=lambda r: r["invoice_id"]))
    print("swap, ties", swap, ties)
    if not swap:
        original = snapshot
    print("changed", sum(a != b for a, b in zip(snapshot, original)))
    for tier, rows in groups(snapshot, "tier").items():
        print(tier, sum(r["lost"] for r in rows), len(rows))
    active = [r for r in snapshot if not r["lost"]]
    print("active", len(active), Counter(r["state"] for r in active))
    for cohort in (active, [r for r in active if r["state"] == "paid"]):
        print({k: round(mean(r["mrr"] for r in rows), 2) for k, rows in groups(cohort, "region").items()})
print("account IDs with only conflicts", len(groups(raw, "account_id")) - len(accounts))
print("2024 conflict choices", [[(r["state"], r["net"]) for r in rs] for rs in conflicts if rs[0]["date"].year == 2024])
print("ambiguous dates by format", Counter(r["invoice_date"][2] for r in raw if parse_date(r["invoice_date"])[1]))
print("flipped pre-signup", sum(r["flipped"] < parse_date(r["signup_date"], True)[0] for r in base))
print("discounted, within 1 of expected", sum(int(r["discount_pct"]) > 0 for r in base),
      sum(abs(abs(r["amount_num"]) - r["expected"] * fx[r["currency"]]) <= 1 and int(r["discount_pct"]) > 0 for r in base))
print("2024 paid divide", sum(r["amount_num"]/fx[r["currency"]] for r in base if r["state"]=="paid" and r["date"].year==2024))
print("dates by year", Counter(r["date"].year for r in base))
print("repeated signup differences",sum(len({parse_date(r["signup_date"])[0] for r in rows})>1 for rows in accounts.values()))
print("pending/failed",sum(r["usd"] for r in base if r["state"] in ("pending","failed")))
print("whole-number amount strings", sum("." not in r["amount"] for r in base))
print("2024 paid by currency", {k: sum(r["amount_num"] for r in rows) for k,rows in
      groups([r for r in base if r["state"] == "paid" and r["date"].year==2024], "currency").items()})
print("future snapshot rows", sum(str(r["date"]) > "2026-12-27" for r in original))
# D7: rank before rounding. Only the latest score applies.
net = {k: sum(r["net"] for r in rows) for k, rows in accounts.items()}
top = sorted(net, key=lambda k: (-net[k], k))[:5]
scores = {r["account_id"]: r["csat_score"] for r in original}
for k in top:
    print("D7", k, net[k].quantize(D("0.01"), rounding=ROUND_HALF_UP),
          scores[k] or "unknown", "names", len(groups(accounts[k], "account_name")))

# Each disputed invoice has one account and two possible statuses in this export.
upper = {}
for pair in conflicts:
    k = pair[0]["account_id"]
    upper[k] = upper.get(k, net.get(k, 0)) + max(r["net"] for r in pair)
print("D7 disputed IDs affect top five directly", bool(set(top) & upper.keys()),
      "highest possible affected net", max(upper.values()))
for state in ("pending", "failed"):
    rows = [r for r in base if r["state"] == state]
    print("D7", state, len(rows), sum(r["usd"] for r in rows))
extra = [r["usd"] for pair in conflicts for r in pair if r["state"] in ("pending", "failed")]
print("D7 possible additional exposure", len(extra), sum(extra))


# D5 diagnostics use the original date convention, not the sensitivity run.
names = groups(base, "account_name")
print("names, names spanning IDs", len(names),
      sum(len(groups(rows, "account_id")) > 1 for rows in names.values()))
cutoff = max(r["date"] for r in base)
latest = {r["account_id"]: r["date"] for r in original}
print("IDs with newer disputed invoices", len({
    r["account_id"] for pair in conflicts for r in pair
    if r["account_id"] in latest and r["date"] > latest[r["account_id"]]
}))
eligible = [r for r in original if not r["lost"]]
print("non-churned IDs over 365 days old", sum((cutoff-r["date"]).days > 365 for r in eligible))
print("non-churned IDs without a retained paid invoice",
      sum(all(x["state"] != "paid" for x in accounts[r["account_id"]]) for r in eligible))
current = [r for r in eligible if r["state"] not in ("void", "refunded")]
print("excluding void and refunded", len(current),
      {k: round(mean(r["mrr"] for r in rows), 2) for k, rows in groups(current, "region").items()})

# Compare cohorts without changing the primary snapshot.
for plan in ("Enterprise", "Starter"):
    cohort = [r for r in original if r["tier"] == plan]
    stable = [r for r in cohort if
              len({(i["tier"], i["lost"]) for i in accounts[r["account_id"]]}) == 1]
    recent = [r for r in cohort if (cutoff - r["date"]).days <= 365]
    for label, rows in (("all", cohort), ("stable", stable), ("recent", recent)):
        lost = sum(r["lost"] for r in rows)
        print(f"D6 {plan} {label}: {lost}/{len(rows)} ({lost / len(rows):.2%})")
