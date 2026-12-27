import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.agent import ask
from app.pipeline import FIELDS, build


def invoice(key, **changes):
    row = dict.fromkeys(FIELDS, "")
    row.update(invoice_id=key, account_id="A", invoice_date="2024-01-01",
               signup_date="2023-01-01", status="Paid", currency="USD",
               amount="100", region="NA", plan="Professional", seats="2",
               discount_pct="10", billing_cycle="yearly", churned="N")
    return {**row, **changes}


class PipelineTests(unittest.TestCase):
    def fixture(self, rows, **kwargs):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            with path.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            db = build(path, **kwargs)
            self.addCleanup(db.close)
            return db

    def test_normalize_before_conflicts(self):
        rows = [invoice("01"), invoice("01"), invoice("01", status="success", amount="$100.00"),
                invoice("1"), invoice("1", status="pending"),
                invoice("2", plan="unknown1"), invoice("2", plan="unknown2")]
        for order in (rows, reversed(rows)):
            db = self.fixture(order)
            self.assertEqual(db.sql("select invoice_id, net_usd, len(source_rows) from invoices").fetchall(),
                             [("01", 100, 3)])
            self.assertEqual(db.sql("select count(distinct invoice_id) from quarantine").fetchone(), (2,))

    def test_signed_fx_and_boundaries(self):
        db = self.fixture([invoice("1", currency="EUR", amount="€100"),
                           invoice("2", status="REFUND", amount="$-20", invoice_date="2024-12-31"),
                           invoice("3", status="awaiting", amount="50"),
                           invoice("4", invoice_date="2025-01-01"),
                           invoice("5", invoice_date="2023-12-31")])
        self.assertEqual(db.sql("""select sum(net_usd) from invoices
            where invoice_date >= '2024-01-01' and invoice_date < '2025-01-01'""").fetchone(), (88,))

    def test_latest_before_activity_filter_and_annual_mrr(self):
        db = self.fixture([invoice("1", churned="yes"), invoice("2", status="pending",
                           invoice_date="02/28/2024", currency="GBP"),
                           invoice("3", invoice_date="2025-01-01", churned="Y")],
                          cutoff=date(2024, 12, 31))
        self.assertEqual(db.sql("select invoice_id, region, mrr_usd from accounts").fetchone(),
                         ("2", "NA", Decimal("178.20")))

    def test_low_csat_threshold_and_revenue_tie(self):
        # None of the export's top five has a known low score.
        db = self.fixture([invoice("1", account_id="B", csat_score="3"),
                           invoice("2", account_id="A", csat_score="2")])
        answer = ask(db, "Top five accounts by net revenue")
        self.assertEqual([(row[0], row[3]) for row in answer.rows],
                         [("A", "low"), ("B", "above threshold")])

    def test_ties_and_missing_values(self):
        db = self.fixture([invoice("1"), invoice("2"), invoice("3", account_id="B", churned=""),
                           invoice("4", account_id="C", seats="0")])
        self.assertEqual(db.sql("select count(*) from snapshot_ties").fetchone(), (1,))
        self.assertEqual(db.sql("select count(*), count(churned), count(mrr_usd) from accounts").fetchone(),
                         (2, 1, 0))

    def test_invalid_tokens_never_become_revenue(self):
        db = self.fixture([invoice("1", amount="€20"), invoice("2", amount="1,23"),
                           invoice("3", status="refunded"), invoice("4", status="maybe"),
                           invoice("5", currency="CAD"), invoice("6", amount="-25")])
        self.assertEqual(db.sql("select count(net_usd) from invoices").fetchone(), (0,))

    def test_calendar_dates(self):
        db = self.fixture([invoice("1", invoice_date="05-01-2024"),
                           invoice("2", invoice_date="01/05/2024"),
                           invoice("3", invoice_date="2024-01-05T00:00Z")])
        self.assertEqual(db.sql("""select count(invoice_date), count(distinct invoice_date),
            min(invoice_date), sum(invoice_ambiguous::int) from invoices""").fetchone(),
                         (2, 1, date(2024, 1, 5), 2))

    def test_missing_and_duplicate_rates(self):
        with TemporaryDirectory() as folder:
            rates = Path(folder) / "fx.csv"
            rates.write_text("currency,usd_rate\nUSD,1\n")
            db = self.fixture([invoice("1", currency="GBP")], rates=rates)
            self.assertEqual(db.sql("select net_usd, money_error from invoices").fetchone(),
                             (None, "missing FX rate"))
            rates.write_text("currency,usd_rate\nUSD,1\nUSD,1\n")
            with self.assertRaisesRegex(ValueError, "unique"):
                self.fixture([invoice("1")], rates=rates)


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = build()
        cls.addClassCleanup(cls.db.close)

        # Compute outside the expected failure so SQL errors still fail the suite.
        cls.recurring, cls.conflicts = cls.db.sql("""
            SELECT count(*), count(*) FILTER (signup_dates > 1)
            FROM (
                SELECT account_id, count(DISTINCT signup_date) AS signup_dates
                FROM invoices GROUP BY account_id HAVING count(*) > 1
            )
        """).fetchone()

    def test_signup_date_profile_matches_export(self):
        self.assertEqual((self.recurring, self.conflicts), (977, 976))

    @unittest.expectedFailure
    def test_one_signup_date_per_account(self):
        """Source limitation: 976 of 977 recurring account IDs have conflicting signup dates."""
        self.assertEqual(self.conflicts, 0)

    def test_reconciliation(self):
        self.assertEqual(self.db.sql("from audit").fetchone(), (5125, 82, 27))
        self.assertEqual(self.db.sql("select count(*), count(money_error) from invoices").fetchone(),
                         (4984, 0))
        self.assertEqual(self.db.sql("select count(*), count(distinct invoice_id) from quarantine").fetchone(),
                         (32, 16))
        self.assertEqual(self.db.sql("""select invoice_id, net_usd, len(source_rows) from invoices
            where invoice_id in ('INV-104161', 'INV-102032', 'INV-103655') order by 1""").fetchall(),
                         [("INV-102032", 2450, 2), ("INV-104161", 44100, 2)])

    def test_2024_revenue(self):
        result = self.db.sql("""select sum(amount_usd) filter (status = 'paid'), sum(net_usd)
            from invoices where invoice_date >= '2024-01-01' and invoice_date < '2025-01-01'""")
        self.assertEqual(result.fetchone(), (Decimal("32655352.3697"), Decimal("30724069.5683")))

    def test_snapshot(self):
        self.assertEqual(self.db.sql("""select count(*), count(mrr_usd), sum(multiple_names),
            sum(newer_quarantine), sum(stale) filter (not churned) from accounts""").fetchone(),
                         (3803, 3054, 973, 1, 2854))
        self.assertEqual(self.db.sql("""select region, count(mrr_usd), sum(mrr_usd)
            from accounts group by region order by avg(mrr_usd) desc limit 1""").fetchone(),
                         ("APAC", 752, Decimal("4635347.15")))
        self.assertEqual(self.db.sql("""select plan, sum(churned), count(churned) from accounts
            where plan in ('Starter', 'Enterprise') group by plan order by plan""").fetchall(),
                         [("Enterprise", 170, 778), ("Starter", 353, 1879)])
