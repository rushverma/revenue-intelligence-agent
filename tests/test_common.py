import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from app.common.dates import parse_date, year_bounds
from app.common.numbers import bounded_integer, display, local_amount, small_decimal
from app.common.records import records


class SharedRulesTests(unittest.TestCase):
    def test_calendar_rules(self):
        self.assertEqual(parse_date("03/04/2024"), (date(2024, 3, 4), True))
        self.assertEqual(parse_date("03-04-2024"), (date(2024, 4, 3), True))
        self.assertEqual(parse_date("2024-01-01T00:00:00Z"), (None, False))
        self.assertEqual(year_bounds(2024), ("2024-01-01", "2025-01-01"))

    def test_numeric_inputs_and_presentation(self):
        self.assertEqual(small_decimal("0"), Decimal("0"))
        self.assertIsNone(small_decimal("1.234"))
        self.assertIsNone(bounded_integer("0", 1, 5))
        self.assertEqual(local_amount("€-1,200.05", "EUR"), Decimal("-1200.05"))
        self.assertIsNone(local_amount("1,200.05 EUR", "USD"))
        self.assertEqual(display(Decimal("12.345")), "12.35")
        self.assertEqual(display(Decimal("-12.345")), "-12.35")
        self.assertEqual(display(None), "unknown")

    def test_structural_validation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "source.csv"
            for invalid in ("key\n1\n", "key,value\n1\n", "key,value\n1,2,3\n"):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    list(records(path, ["key", "value"]))
