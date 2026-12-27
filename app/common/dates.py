"""Calendar dates only. Never convert invoice dates to timestamps."""
from datetime import date, datetime


def parse_date(raw):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%b %d %Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            value = datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
        ambiguous = fmt in ("%m/%d/%Y", "%d-%m-%Y") and value.day <= 12 and value.day != value.month
        return value, ambiguous
    return None, False


def year_bounds(year):
    """Inclusive start and exclusive end, ready to bind as ISO dates."""
    return date(year, 1, 1).isoformat(), date(year + 1, 1, 1).isoformat()
