"""Command line entry point.

    python3 -m expense_digest.cli demo                       the sample business, no keys
    python3 -m expense_digest.cli run --statements DIR ...   a real run
    python3 -m expense_digest.cli formats                    what statement shapes are recognised
    python3 -m expense_digest.cli explain --text "..."       why a line got its category
    python3 -m expense_digest.cli schedule --weekday mon     send it every week, unattended
"""
from __future__ import annotations

import argparse
import os

from .anomalies import run_checks, split_periods
from .categorize import Rules
from .config import Config
from .digest import build_digest, render_text
from .emailer import ConsoleEmailer, FileEmailer, SMTPEmailer
from .parsers import parse_receipts, parse_statements
from .parsers.receipts import match_receipts
from .parsers.statements import describe_formats
from .schedule import next_run, run_forever

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(HERE, "sample_data")


def collect(statements_dir: str, receipts_dir: str) -> tuple[list, list[str], list[str]]:
    transactions = parse_statements(statements_dir)
    receipts = parse_receipts(receipts_dir)
    unreadable = [receipt["path"] for receipt in receipts if receipt["unreadable"]]
    readable = [receipt for receipt in receipts if not receipt["unreadable"]]
    unmatched = match_receipts(transactions, readable)
    return transactions, unmatched, unreadable


def run_once(config: Config, channel: str) -> str:
    transactions, unmatched, unreadable = collect(config.statements_dir, config.receipts_dir)
    rules = Rules.load(extra_path=config.rules_path)
    digest = build_digest(
        transactions, period_days=config.period_days, business=config.business_name, rules=rules
    )
    digest.unmatched_receipts = unmatched
    digest.unreadable_receipts = unreadable

    if channel == "smtp":
        emailer = SMTPEmailer(
            host=config.smtp_host,
            port=config.smtp_port,
            user=config.smtp_user,
            password=config.smtp_password,
            sender=config.sender,
            business=config.business_name,
        )
    elif channel == "console":
        emailer = ConsoleEmailer(business=config.business_name)
    else:
        emailer = FileEmailer(out_dir=config.out_dir, business=config.business_name)
    return emailer.send(digest, config.recipient)


def demo() -> None:
    config = Config()
    config.statements_dir = os.path.join(SAMPLE, "statements")
    config.receipts_dir = os.path.join(SAMPLE, "receipts")
    config.out_dir = os.path.join(os.getcwd(), "out")
    config.business_name = "Kettle & Co"

    transactions, unmatched, unreadable = collect(config.statements_dir, config.receipts_dir)
    rules = Rules.load()
    digest = build_digest(transactions, period_days=7, business=config.business_name, rules=rules)
    digest.unmatched_receipts = unmatched
    digest.unreadable_receipts = unreadable

    print(render_text(digest, config.business_name))
    print()
    if unmatched:
        print("Receipts with no matching statement line:")
        for path in unmatched:
            print(f"  {os.path.basename(path)}")
    if unreadable:
        print("Receipts that could not be read here (needs pdftotext or tesseract):")
        for path in unreadable:
            print(f"  {os.path.basename(path)}")
    if unmatched or unreadable:
        print()

    saved = FileEmailer(out_dir=config.out_dir, business=config.business_name).send(
        digest, "owner@example.com"
    )
    print(f"HTML digest written to {saved}")
    print(f"Plain text digest written to {os.path.join(config.out_dir, 'digest.txt')}")


def formats_report() -> None:
    print("Statement formats recognised by header, not by file name:")
    for spec in describe_formats():
        print(f"  {spec['key']:12} {spec['label']}")
    print("  generic      any file with a date, a description and an amount or debit/credit pair")

    folder = os.path.join(SAMPLE, "other_formats")
    if os.path.isdir(folder):
        from .parsers.detect import detect_format
        import csv

        print("\nWhat the sample files in sample_data/other_formats detect as:")
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".csv"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            spec, index, _ = detect_format(rows)
            label = spec.key if spec else "generic"
            print(f"  {name:24} {label:12} (header on row {index + 1})")


def explain(text: str, rules_path: str) -> None:
    rules = Rules.load(extra_path=rules_path)
    category, rule = rules.categorise(text)
    print(f"{text}\n  category: {category}")
    if rule:
        print(f"  rule:     {rule.pattern}")
        print(f"  note:     {rule.note or 'none'}")
        print(f"  source:   {rule.source}")
    else:
        print("  no rule matched, so it lands in Uncategorised and needs a rule")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly expense and anomaly digest")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="run the digest over the sample statements")
    sub.add_parser("formats", help="list the statement formats that are recognised")

    run_cmd = sub.add_parser("run", help="run the digest over your own exports")
    run_cmd.add_argument("--statements", default="")
    run_cmd.add_argument("--receipts", default="")
    run_cmd.add_argument("--out", default="")
    run_cmd.add_argument("--to", default="")
    run_cmd.add_argument("--days", type=int, default=0)
    run_cmd.add_argument("--business", default="")
    run_cmd.add_argument("--rules", default="")
    run_cmd.add_argument("--channel", default="file", choices=["file", "console", "smtp"])

    schedule_cmd = sub.add_parser("schedule", help="send the digest every week")
    schedule_cmd.add_argument("--weekday", default="")
    schedule_cmd.add_argument("--at", default="")
    schedule_cmd.add_argument("--channel", default="smtp", choices=["file", "console", "smtp"])
    schedule_cmd.add_argument("--once", action="store_true", help="print the next run time and exit")

    explain_cmd = sub.add_parser("explain", help="show why a statement line gets its category")
    explain_cmd.add_argument("--text", required=True)
    explain_cmd.add_argument("--rules", default="")

    args = parser.parse_args(argv)
    config = Config.from_env()

    if args.command == "demo":
        demo()
        return 0

    if args.command == "formats":
        formats_report()
        return 0

    if args.command == "explain":
        explain(args.text, args.rules or config.rules_path)
        return 0

    if args.command == "run":
        config.statements_dir = args.statements or config.statements_dir
        config.receipts_dir = args.receipts or config.receipts_dir
        config.out_dir = args.out or config.out_dir
        config.recipient = args.to or config.recipient
        config.period_days = args.days or config.period_days
        config.business_name = args.business or config.business_name
        config.rules_path = args.rules or config.rules_path
        result = run_once(config, args.channel)
        print(f"digest sent via {args.channel}: {result}")
        return 0

    config.schedule_weekday = args.weekday or config.schedule_weekday
    config.schedule_time = args.at or config.schedule_time
    if args.once:
        from datetime import datetime

        print(f"next digest: {next_run(datetime.now(), config.schedule_weekday, config.schedule_time)}")
        return 0

    print(
        f"running every {config.schedule_weekday} at {config.schedule_time}, "
        f"sending to {config.recipient} over {args.channel}"
    )
    run_forever(lambda: run_once(config, args.channel), config.schedule_weekday, config.schedule_time)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
