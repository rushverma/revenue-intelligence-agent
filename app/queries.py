"""Read-only templates. User values enter SQL only through bound parameters."""
from .common.dates import year_bounds


SQL = {
    "revenue": """SELECT sum(paid_usd) AS paid_usd,
       sum(refund_usd) AS refunds_usd,
       sum(net_usd) AS net_usd
FROM {ledger}""",
    "refunds": """SELECT count(*) AS refunds, sum(refund_usd) AS refunds_usd
FROM {ledger} WHERE refund_usd IS NOT NULL""",
    "mrr": """SELECT region, count(*) AS active_ids, avg(mrr_usd) AS avg_mrr_usd
FROM accounts
WHERE mrr_usd IS NOT NULL AND region IS NOT NULL
GROUP BY region ORDER BY avg_mrr_usd DESC, region LIMIT 1""",
    "churn": """SELECT plan, count(*) FILTER (churned) AS churned_ids,
       count(churned) AS known_ids,
       100.0 * count(*) FILTER (churned) / nullif(count(churned), 0) AS churn_pct
FROM accounts WHERE plan IN ('Enterprise', 'Starter')
GROUP BY plan ORDER BY plan""",
    "ranking": """SELECT i.account_id, sum(i.net_usd) AS net_usd, a.csat_score,
       CASE WHEN a.csat_score IS NULL THEN 'unknown'
            WHEN a.csat_score <= 2 THEN 'low' ELSE 'above threshold' END AS csat_flag,
       a.multiple_names
FROM invoices i LEFT JOIN accounts a USING (account_id)
WHERE i.invoice_date IS NOT NULL AND i.net_usd IS NOT NULL
GROUP BY ALL ORDER BY net_usd DESC, i.account_id LIMIT 5""",
    "exposure": """SELECT coalesce(status, 'total') AS status, count(*) AS invoices,
       sum(amount_usd) AS exposure_usd
FROM {ledger} WHERE status IN ('pending', 'failed') AND money_error IS NULL
GROUP BY ROLLUP(status) ORDER BY grouping(status), status""",
}


def statement(metric, year=None):
    template = SQL[metric]
    if year is None:
        return template.format(ledger="invoices"), ()
    if "{ledger}" not in template:
        raise ValueError("Account metrics use the full snapshot. Remove the year filter.")
    period = """WITH period AS (
    SELECT * FROM invoices WHERE invoice_date >= ?::DATE AND invoice_date < ?::DATE
)
"""
    return period + template.format(ledger="period"), year_bounds(year)
