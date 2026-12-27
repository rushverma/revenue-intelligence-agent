-- Keep invalid financial inputs visible without counting them as zero revenue.
CREATE VIEW invoices AS
WITH checked AS (
    SELECT r.* EXCLUDE (account_name), fx.usd_rate,
           CASE WHEN status IS NULL THEN 'unknown status'
                WHEN usd_rate IS NULL THEN 'missing FX rate'
                WHEN amount_local IS NULL THEN 'invalid amount'
                WHEN (status = 'refunded') <> (amount_local < 0) THEN 'invalid sign'
           END AS money_error,
           invoice_date IS NULL AS invalid_invoice_date,
           signup_date IS NULL AS invalid_signup_date,
           plan IS NULL OR billing_cycle IS NULL AS unknown_category
    FROM resolved r LEFT JOIN fx USING (currency)
), converted AS (
    SELECT *, CASE WHEN money_error IS NULL
                   THEN (amount_local * usd_rate)::DECIMAL(22,4) END AS amount_usd
    FROM checked
), components AS (
    SELECT *, CASE WHEN status = 'paid' THEN amount_usd END AS paid_usd,
              CASE WHEN status = 'refunded' THEN -amount_usd END AS refund_usd
    FROM converted
)
SELECT *, CASE WHEN money_error IS NULL THEN
           (coalesce(paid_usd, 0) - coalesce(refund_usd, 0))::DECIMAL(22,4)
       END AS net_usd
FROM components;

-- Rank all eligible invoices before looking at churn or payment.
CREATE VIEW latest AS
SELECT r.*, cutoff
FROM resolved r CROSS JOIN reporting
WHERE invoice_date <= cutoff
QUALIFY invoice_date = max(invoice_date) OVER (PARTITION BY account_id);

CREATE VIEW snapshot_ties AS
SELECT account_id FROM latest GROUP BY account_id HAVING count(*) > 1;

CREATE VIEW accounts AS
WITH names AS (
    SELECT account_id, count(DISTINCT account_name) > 1 AS multiple_names
    FROM resolved CROSS JOIN reporting
    WHERE invoice_date <= cutoff
    GROUP BY account_id
), disputed AS (
    SELECT account_id, max(invoice_date) AS disputed_date
    FROM quarantine CROSS JOIN reporting
    WHERE invoice_date <= cutoff
    GROUP BY account_id
)
SELECT account_id, invoice_id, invoice_date, cutoff, region, plan, churned, csat_score,
       multiple_names, cutoff - invoice_date > 365 AS stale,
       coalesce(disputed_date > invoice_date, false) AS newer_quarantine,
       -- List prices are monthly USD. No invoice FX or annual multiplier applies.
       CASE WHEN churned IS FALSE THEN
           (CASE plan WHEN 'Starter' THEN 49 WHEN 'Pro' THEN 99 WHEN 'Enterprise' THEN 299 END
            * seats::BIGINT * (100 - discount_pct) * 0.01)::DECIMAL(22,4)
       END AS mrr_usd
FROM latest
JOIN names USING (account_id)
LEFT JOIN disputed USING (account_id)
ANTI JOIN snapshot_ties USING (account_id);
