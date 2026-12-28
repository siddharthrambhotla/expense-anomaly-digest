"""Command line entry point.

    python3 -m expense_digest.cli demo
    python3 -m expense_digest.cli run --statements DIR --receipts DIR --out DIR --to you@example.com
"""
from __future__ import annotations

import argparse
import os

from .digest import build_digest, render_text
from .emailer import ConsoleEmailer, FileEmailer, SMTPEmailer
from .parsers import match_receipts, parse_receipts, parse_statements

HERE = os.path.dirname(os.path.dirname(__file__))
SAMPLE = os.path.join(HERE, "sample_data")


def collect(statements_dir: str, receipts_dir: str) -> tuple[list, list[str]]:
    transactions = parse_statements(statements_dir)
    receipts = parse_receipts(receipts_dir)
    unmatched = match_receipts(transactions, receipts)
    return transactions, unmatched


def run(
    statements_dir: str,
    receipts_dir: str,
    out_dir: str,
    to: str,
    days: int,
    business: str,
    channel: str,
) -> str:
    transactions, unmatched = collect(statements_dir, receipts_dir)
    digest = build_digest(transactions, period_days=days, business=business)
    digest.unmatched_receipts = unmatched

    if channel == "smtp":
        emailer = SMTPEmailer(business=business)
    elif channel == "console":
        emailer = ConsoleEmailer(business=business)
    else:
        emailer = FileEmailer(out_dir=out_dir, business=business)
    return emailer.send(digest, to)


def demo() -> None:
    statements_dir = os.path.join(SAMPLE, "statements")
    receipts_dir = os.path.join(SAMPLE, "receipts")
    out_dir = os.path.join(os.getcwd(), "out")

    transactions, unmatched = collect(statements_dir, receipts_dir)
    digest = build_digest(transactions, period_days=7, business="Kettle & Co")
    digest.unmatched_receipts = unmatched

    print(render_text(digest, "Kettle & Co"))
    print()
    if unmatched:
        print("Receipts with no matching statement line:")
        for path in unmatched:
            print(f"  {os.path.basename(path)}")
        print()

    saved = FileEmailer(out_dir=out_dir, business="Kettle & Co").send(digest, "owner@example.com")
    print(f"HTML digest written to {saved}")
    print(f"Plain text digest written to {os.path.join(out_dir, 'digest.txt')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly expense and anomaly digest")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="run the digest over the sample statements")

    run_cmd = sub.add_parser("run", help="run the digest over your own exports")
    run_cmd.add_argument("--statements", required=True, help="folder of bank or card CSV exports")
    run_cmd.add_argument("--receipts", default="", help="folder of receipt PDFs or text files")
    run_cmd.add_argument("--out", default="out", help="where to write the digest")
    run_cmd.add_argument("--to", default="owner@example.com", help="who the digest goes to")
    run_cmd.add_argument("--days", type=int, default=7, help="length of the reporting period")
    run_cmd.add_argument("--business", default="Kettle & Co")
    run_cmd.add_argument("--channel", default="file", choices=["file", "console", "smtp"])

    args = parser.parse_args(argv)
    if args.command == "demo":
        demo()
        return 0

    result = run(
        args.statements,
        args.receipts,
        args.out,
        args.to,
        args.days,
        args.business,
        args.channel,
    )
    print(f"digest sent via {args.channel}: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
