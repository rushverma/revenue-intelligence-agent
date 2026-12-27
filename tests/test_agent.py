import unittest

from app.agent import QUESTIONS, Unsupported, ask
from app.pipeline import build


class QuestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = build()
        cls.addClassCleanup(cls.db.close)

    def test_stakeholder_answers_and_sql_replay(self):
        expected = [
            ("32,655,352.37", "1,931,282.80", "30,724,069.57"),
            ("APAC | 752 | 6,164.03",),
            ("290 | 8,893,303.77",),
            ("Enterprise | 170 | 778 | 21.85", "Starter | 353 | 1879 | 18.79"),
            ("ACC-1420 | 1,208,092.75 | unknown | unknown", "ACC-5211 | 1,085,078.48"),
            ("failed | 396", "pending | 498", "total | 894 | 28,983,255.81"),
        ]
        self.assertEqual(len(expected), len(QUESTIONS))
        for question, values in zip(QUESTIONS, expected):
            with self.subTest(question=question):
                answer = ask(self.db, question)
                for value in values:
                    self.assertIn(value, str(answer))
                self.assertIn(answer.sql, str(answer))
                self.assertEqual(self.db.execute(answer.sql, answer.params).fetchall(), answer.rows)

    def test_paraphrases(self):
        alternatives = ["Show net revenue for 2024", "Region with highest avg MRR",
                        "How much did we refund?", "Compare Enterprise vs Starter churn",
                        "Top five accounts by net revenue", "Pending and failed invoice exposure"]
        for question, alternate in zip(QUESTIONS, alternatives):
            with self.subTest(question=alternate):
                self.assertEqual(ask(self.db, alternate).rows, ask(self.db, question).rows)

    def test_year_is_bound_and_respected(self):
        for metric in ("revenue", "refunds", "pending/failed exposure"):
            answer = ask(self.db, metric + " in 2024")
            self.assertNotIn("2024", answer.sql)
            self.assertEqual(answer.params, ("2024-01-01", "2025-01-01"))
            self.assertNotEqual(answer.rows, ask(self.db, metric + " in 2023").rows)
        self.assertIn("No matching financial data", str(ask(self.db, "Revenue for 1999")))

    def test_unsupported_questions_never_execute(self):
        for question in ("Forecast next quarter", "Revenue for APAC in 2024",
                         "Revenue and churn", "Average MRR", "Enterprise vs Starter churn in 2024",
                         "Revenue in 2024; DROP TABLE resolved", "Top 5 accounts by revenue in 2024",
                         "Revenue in 2023 and 2024", "Show revenue in EUR", ""):
            with self.subTest(question=question), self.assertRaises(Unsupported):
                ask(None, question)
