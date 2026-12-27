import unittest

import duckdb

from app.agent import QUESTIONS, Unsupported, ask
from app.queries import SQL, statement
from app.pipeline import build


class QuestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = build()
        cls.addClassCleanup(cls.db.close)

    def check_answer(self, question, *expected_rows):
        answer = ask(self.db, question)
        rendered = str(answer)
        self.assertEqual(rendered.splitlines()[1:1 + len(answer.rows)], list(expected_rows))
        self.assertIn(answer.sql, rendered)
        self.assertIn(f"Parameters {answer.params}", rendered)
        self.assertEqual(self.db.execute(answer.sql, answer.params).fetchall(), answer.rows)

    def test_2024_paid_refunds_and_net(self):
        self.check_answer(QUESTIONS[0], "32,655,352.37 | 1,931,282.80 | 30,724,069.57")

    def test_leading_region_by_mrr(self):
        self.check_answer(QUESTIONS[1], "APAC | 752 | 6,164.03")

    def test_refund_count_and_amount(self):
        self.check_answer(QUESTIONS[2], "290 | 8,893,303.77")

    def test_enterprise_vs_starter_churn(self):
        self.check_answer(QUESTIONS[3], "Enterprise | 170 | 778 | 21.85",
                          "Starter | 353 | 1879 | 18.79")

    def test_top_five_in_order_with_csat(self):
        self.check_answer(
            QUESTIONS[4],
            "ACC-7509 | 1,210,592.75 | 4 | above threshold | True",
            "ACC-1420 | 1,208,092.75 | unknown | unknown | True",
            "ACC-9946 | 1,205,642.75 | 4 | above threshold | False",
            "ACC-1196 | 1,107,352.84 | 3 | above threshold | True",
            "ACC-5211 | 1,085,078.48 | 5 | above threshold | False",
        )

    def test_pending_and_failed_exposure(self):
        self.check_answer(QUESTIONS[5], "failed | 396 | 13,157,652.28",
                          "pending | 498 | 15,825,603.53", "total | 894 | 28,983,255.81")

    def test_paraphrases(self):
        alternatives = ["Show net revenue for 2024", "Region with highest avg MRR",
                        "How much did we refund?", "Compare Enterprise vs Starter churn",
                        "Top five accounts by net revenue", "Pending and failed invoice exposure"]
        self.assertEqual(len(QUESTIONS), len(alternatives))
        for question, alternate in zip(QUESTIONS, alternatives):
            with self.subTest(question=alternate):
                self.assertEqual(ask(self.db, alternate).rows, ask(self.db, question).rows)

    def test_finance_paraphrases(self):
        for question, original in [
            ("How much revenue did we recognize in 2024?", QUESTIONS[0]),
            ("Which region has the highest average MRR per customer?", QUESTIONS[1]),
            ("Compare churn between Starter and Enterprise", QUESTIONS[3]),
            ("Starter versus Enterprise churn rate", QUESTIONS[3]),
        ]:
            with self.subTest(question=question):
                self.assertEqual(ask(self.db, question).rows, ask(self.db, original).rows)

    def test_partial_year_warning(self):
        for metric in ("revenue", "refunds", "pending/failed exposure"):
            with self.subTest(metric=metric):
                for year, boundary in ((2021, "2021-01-19"), (2027, "2027-07-23")):
                    answer = ask(self.db, f"{metric} in {year}")
                    self.assertIn("Partial year", answer.context)
                    self.assertIn(boundary, answer.context)
                for suffix in ("", " in 2024", " in 1999"):
                    self.assertNotIn("Partial year", ask(self.db, metric + suffix).context)

    def test_year_is_bound_and_respected(self):
        for metric in ("revenue", "refunds", "pending/failed exposure"):
            answer = ask(self.db, metric + " in 2024")
            self.assertNotIn("2024", answer.sql)
            self.assertEqual(answer.params, ("2024-01-01", "2025-01-01"))
            self.assertNotEqual(answer.rows, ask(self.db, metric + " in 2023").rows)
        self.assertIn("No matching financial data", str(ask(self.db, "Revenue for 1999")))

    def test_templates_are_single_selects(self):
        for metric in SQL:
            for year in (None, 2024):
                with self.subTest(metric=metric, year=year):
                    if year and metric not in ("revenue", "refunds", "exposure"):
                        with self.assertRaises(ValueError):
                            statement(metric, year)
                        continue
                    sql, params = statement(metric, year)
                    parsed = self.db.extract_statements(sql)
                    self.assertEqual([s.type for s in parsed], [duckdb.StatementType.SELECT])
                    self.assertEqual(len(params), 2 if year else 0)

    def test_unsupported_questions_never_execute(self):
        for question in ("Forecast next quarter", "Revenue for APAC in 2024",
                         "Revenue and churn", "Average MRR", "Starter vs Enterprise",
                         "Compare churn between Starter and Pro", "Enterprise vs Starter churn in 2024",
                         "Revenue in 2024; DROP TABLE resolved", "Top 5 accounts by revenue in 2024",
                         "Revenue in 2023 and 2024", "Show revenue in EUR", ""):
            with self.subTest(question=question), self.assertRaises(Unsupported):
                ask(None, question)
