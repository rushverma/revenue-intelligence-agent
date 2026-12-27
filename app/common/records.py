"""Validate CSV structure before applying domain rules."""
import csv
from pathlib import Path


def records(path, fields):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != sorted(fields):
            raise ValueError(f"{path.name}: expected columns {', '.join(fields)}")
        for number, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"{path.name}: malformed record {number}")
            yield number, row
