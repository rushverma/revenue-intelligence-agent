"""Run the six-question demo or ask one question."""
import argparse
import csv

import duckdb

from .agent import QUESTIONS, Unsupported, ask
from .pipeline import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="one quoted question")
    args = parser.parse_args()
    try:
        with build() as db:
            for question in QUESTIONS if args.question is None else (args.question,):
                answer = ask(db, question)
                print(f"\n{question}")
                print(answer)
    except Unsupported as error:
        parser.error(str(error))
    except (ValueError, OSError, csv.Error, duckdb.Error) as error:
        parser.exit(1, f"Unable to build or query the ledger: {error}\n")


if __name__ == "__main__":
    main()
