"""Turning transactions into the one page the owner actually reads.

Two renderers: plain text for the email body and a single-file HTML page that
needs no images, fonts or scripts, so it opens the same in Gmail, Outlook and a
phone.
"""
from __future__ import annotations

import html
from datetime import date, timedelta

from .anomalies import baseline_span_days, run_checks, split_periods
from .categorize import Rules, apply_categories, spend_by_category
from .models import Digest, Finding, Transaction


def build_digest(
    transactions: list[Transaction],
    period_days: int = 7,
    business: str = "Kettle & Co",
    rules: Rules | None = None,
) -> Digest:
    apply_categories(transactions, rules)
    current, baseline = split_periods(transactions, days=period_days)
    if not current:
        # Nothing to report on: an honest empty digest rather than a crash.
        today = date.today()
        return Digest(
            period_start=today - timedelta(days=period_days - 1),
            period_end=today,
            total_spend=0.0,
            total_income=0.0,
            by_category={},
            top_merchants=[],
            findings=[],
            transactions=[],
        )

    period_end = max(item.date for item in current)
    period_start = period_end - timedelta(days=period_days - 1)

    total_spend = round(sum(item.amount for item in current if item.is_spend), 2)
    total_income = round(sum(-item.amount for item in current if item.amount < 0), 2)

    merchant_totals: dict[str, float] = {}
    for transaction in current:
        if transaction.is_spend:
            merchant_totals[transaction.merchant] = round(
                merchant_totals.get(transaction.merchant, 0.0) + transaction.amount, 2
            )
    top_merchants = sorted(merchant_totals.items(), key=lambda item: item[1], reverse=True)[:5]

    findings = run_checks(
        current,
        baseline,
        period_days=period_days,
        baseline_days=baseline_span_days(baseline),
    )

    return Digest(
        period_start=period_start,
        period_end=period_end,
        total_spend=total_spend,
        total_income=total_income,
        by_category=spend_by_category(current),
        top_merchants=top_merchants,
        findings=findings,
        transactions=current,
    )


def money(value: float, currency: str = "INR") -> str:
    return f"{value:,.2f}"


def render_text(digest: Digest, business: str = "Kettle & Co") -> str:
    lines: list[str] = []
    span = f"{digest.period_start:%d %b} - {digest.period_end:%d %b %Y}"
    lines.append(f"{business.upper()} - WEEKLY MONEY DIGEST")
    lines.append(span)
    lines.append("")
    lines.append(f"Spent      {money(digest.total_spend)}")
    lines.append(f"Received   {money(digest.total_income)}")
    lines.append(f"Net        {money(digest.net)}")
    lines.append("")

    lines.append("Where it went")
    if digest.by_category:
        for category, total in list(digest.by_category.items())[:6]:
            share = (total / digest.total_spend * 100) if digest.total_spend else 0
            lines.append(f"  {category:<26}{money(total):>12}  {share:4.0f}%")
    else:
        lines.append("  no spend in this period")
    lines.append("")

    if digest.top_merchants:
        lines.append("Biggest payees")
        for name, total in digest.top_merchants:
            lines.append(f"  {name:<26}{money(total):>12}")
        lines.append("")

    lines.append(f"Worth a look ({len(digest.findings)})")
    if digest.findings:
        for finding in digest.findings:
            marker = {"alert": "!", "warn": "*", "notice": "-"}.get(finding.severity, "-")
            lines.append(f"  [{marker}] {finding.title}")
            lines.append(f"      {finding.detail}")
    else:
        lines.append("  nothing unusual this week")
    lines.append("")

    with_receipt = sum(1 for item in digest.transactions if item.receipt)
    lines.append(f"Receipts matched: {with_receipt} of {sum(1 for i in digest.transactions if i.is_spend)} spends")
    lines.append("")
    lines.append("Sent by the expense digest agent. Reply to a line to add a note.")
    return "\n".join(lines)


SEVERITY_COLOUR = {"alert": "#b42318", "warn": "#b54708", "notice": "#475467"}


def render_html(digest: Digest, business: str = "Kettle & Co") -> str:
    def esc(value: object) -> str:
        return html.escape(str(value))

    category_rows = "".join(
        f"<tr><td>{esc(category)}</td>"
        f"<td class='num'>{money(total)}</td>"
        f"<td class='num muted'>{(total / digest.total_spend * 100) if digest.total_spend else 0:.0f}%</td></tr>"
        for category, total in list(digest.by_category.items())[:6]
    )
    merchant_rows = "".join(
        f"<tr><td>{esc(name)}</td><td class='num'>{money(total)}</td></tr>"
        for name, total in digest.top_merchants
    )
    finding_blocks = "".join(
        f"<li class='finding' style='border-left:3px solid {SEVERITY_COLOUR.get(finding.severity, '#475467')}'>"
        f"<strong>{esc(finding.title)}</strong><br><span class='muted'>{esc(finding.detail)}</span></li>"
        for finding in digest.findings
    ) or "<li class='finding muted'>Nothing unusual this week.</li>"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(business)} - weekly digest</title>
<style>
  body {{ margin:0; padding:24px; background:#f4f5f7; color:#101828;
         font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; }}
  .sheet {{ max-width:640px; margin:0 auto; background:#fff; border:1px solid #e4e7ec;
            border-radius:10px; padding:28px 30px; }}
  h1 {{ font-size:18px; margin:0 0 2px; letter-spacing:.02em; text-transform:uppercase; }}
  .period {{ color:#667085; font-size:13px; margin-bottom:22px; }}
  .figures {{ display:flex; gap:26px; margin-bottom:24px; }}
  .figure {{ flex:1; }}
  .figure span {{ display:block; color:#667085; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
  .figure strong {{ font-size:22px; font-variant-numeric:tabular-nums; }}
  h2 {{ font-size:13px; text-transform:uppercase; letter-spacing:.06em; color:#475467;
        margin:24px 0 8px; border-bottom:1px solid #eaecf0; padding-bottom:6px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  td {{ padding:5px 0; border-bottom:1px solid #f2f4f7; }}
  td.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .muted {{ color:#667085; }}
  ul {{ list-style:none; padding:0; margin:0; }}
  li.finding {{ padding:8px 12px; margin-bottom:8px; background:#fafbfc; font-size:14px; }}
</style>
</head>
<body>
  <div class="sheet">
    <h1>{esc(business)} &middot; weekly digest</h1>
    <div class="period">{digest.period_start:%d %b} &ndash; {digest.period_end:%d %b %Y}</div>

    <div class="figures">
      <div class="figure"><span>Spent</span><strong>{money(digest.total_spend)}</strong></div>
      <div class="figure"><span>Received</span><strong>{money(digest.total_income)}</strong></div>
      <div class="figure"><span>Net</span><strong>{money(digest.net)}</strong></div>
    </div>

    <h2>Where it went</h2>
    <table>{category_rows}</table>

    <h2>Biggest payees</h2>
    <table>{merchant_rows}</table>

    <h2>Worth a look</h2>
    <ul>{finding_blocks}</ul>

    <p class="muted" style="font-size:12px;margin-top:24px">
      Sent by the expense digest agent. {sum(1 for i in digest.transactions if i.receipt)}
      receipts matched out of {sum(1 for i in digest.transactions if i.is_spend)} spends.
    </p>
  </div>
</body>
</html>
"""
