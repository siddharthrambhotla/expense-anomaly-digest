# Weekly financial anomaly and expense digest

A small business owner exports a bank or card statement once a week, and this
agent turns it into one page: what was spent, where it went, and the few lines
that deserve a second look. It also reads receipt PDFs, matches them to statement
lines, and flags the charges that are wrong rather than merely large.

I built it for the person who is also the finance department: an e-commerce
seller, a cafe or restaurant owner, a solo founder, a small agency. They do not
want accounting software. They want to know in two minutes whether anything this
week is off.

## Run the demo

Nothing to install beyond Python 3.10 or newer.

```bash
python3 -m expense_digest.cli demo
```

That runs over two months of sample statements in `sample_data/` for a small
Bengaluru coffee-equipment seller, prints the digest, and writes a one-page HTML
version to `out/digest.html`.

```
KETTLE & CO - WEEKLY MONEY DIGEST
14 Dec - 20 Dec 2026

Spent      43,620.00
Received   82,650.00
Net        39,030.00

Where it went
  Inventory & supplies         12,500.00    29%
  Shipping & courier           10,500.00    24%
  ...

Worth a look (5)
  [!] Possible duplicate charge at meta ads
      4,200.00 charged twice, 1 day(s) apart (15 Dec and 16 Dec).
  [*] Inventory & supplies is up 8.3x
      12,500.00 this period against a usual 7 days of 1,513.95 (+10,986.05).
  [-] New payee: carton house
      12,500.00 on 17 Dec. Not in any earlier statement.
```

## What it checks

**Duplicate charges.** The same merchant, the same amount, within four days.
Usually a double submit rather than a second purchase, and the most expensive
thing on the page when it is real.

**A category running hot.** This period against the run rate of every earlier
statement, scaled to the length of the period, so a week is compared with what a
normal week costs. Monthly bills such as rent and taxes are shown but never
flagged, because they always look like a spike in a weekly view.

**A charge out of character.** Three times what that merchant usually bills, on a
merchant with at least three charges of history.

**A new payee with real money on it.** A merchant that appears for the first
time, above a threshold. Either a legitimate new supplier or a card being used
without permission.

Every finding carries a severity, the numbers behind it, and the transactions
that produced it, so the owner can check a claim instead of trusting it.

## Reading statements

Every bank exports a different CSV. Rather than ask for a specific format, the
parser reads the header row and maps whatever it finds onto a date, a description
and a signed amount:

| What it accepts | Example |
| --- | --- |
| Date columns | `Date`, `Txn Date`, `Transaction Date`, `Value Date`, `Posted` |
| Description columns | `Narration`, `Description`, `Details`, `Particulars`, `Merchant`, `Memo` |
| One signed amount | `Amount` (positive out, negative in) |
| Separate columns | `Debit` + `Credit`, or `Withdrawal` + `Deposit` |
| Amount styles | `1,240.50`, `Rs. 980`, `(250.00)`, `3200.00 Dr`, `1,000.00 Cr` |
| Dates | `2026-12-17`, `17/12/2026`, `17-12-2026`, `17 Dec 2026` |

Rows it cannot read, such as blank lines, repeated headers and totals, are
skipped rather than guessed at.

Receipts come from a folder of `.txt` or `.pdf` files. PDFs go through
`pdftotext` when it is installed; without it they are skipped and reported, never
silently dropped. A receipt is matched to a statement line by amount, then by the
nearest date within three days, and anything left over is listed as unmatched.

## Running it on your own exports

```bash
python3 -m expense_digest.cli run \
  --statements ./statements \
  --receipts ./receipts \
  --out ./out \
  --to owner@example.com \
  --days 7 \
  --channel file
```

`--channel file` writes `out/digest.html` and `out/digest.txt`. `--channel
console` prints it. `--channel smtp` emails a multipart message, plain text plus
the HTML page, using `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and
`DIGEST_FROM` from the environment. Any SMTP provider works, including a Gmail
app password. Nothing is sent anywhere unless a channel is chosen.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Sixteen tests cover amount and date parsing, both statement header shapes, the
merchant normaliser, the category rules, duplicate detection including the case
that must not fire, new-payee detection, receipt parsing and matching, the period
totals, and both renderers.

## How it fits together

```
parsers.py      CSV statements and receipt PDFs become transactions
categorize.py   ordered regex rules turn a bank line into a category
anomalies.py    duplicates, category spikes, out-of-character charges, new payees
digest.py       the numbers and the one-page text and HTML renderers
emailer.py      console, file and SMTP adapters
cli.py          demo and run
```

Two decisions worth knowing if you extend it:

- **Categories are rules, not a model.** A regex list checked in order, first
  match wins. It is boring on purpose: an owner can see exactly why a line was
  filed where it was, and add a supplier in one line.
- **The baseline is the run rate, not last week.** Comparing a week with the
  single week before it flags everything that happens to be monthly. Comparing it
  with the average of all earlier statements, scaled to seven days, flags what
  actually changed.

## What I have not built yet

- **No bank connection.** It reads exported CSV files. There is no Plaid, Setu,
  Yodlee or direct bank API integration, so someone has to download the export.
  Most banks can schedule that by email, which is the intended workaround.
- **No accounting system sync.** Nothing writes to Tally, Zoho Books or
  QuickBooks. Categories here are the agent's own, not a chart of accounts.
- **Receipts need text.** PDFs are read with `pdftotext`, so a scanned or
  photographed receipt yields nothing. There is no OCR.
- **Multi-currency is stored, not converted.** Each transaction keeps its
  currency code, but totals add them together without an exchange rate, which is
  only correct for a single-currency business.
- **No forecasting or budgets.** It reports what happened, not what should
  happen. No budget, no cash-flow projection, no runway.
- **Categories need a first pass.** Around 85 percent of a normal statement is
  recognised; the rest lands in Uncategorised and the owner adds a rule.
- **One entity, one language.** No multi-company or consolidated group view.
- **No audit trail beyond the files.** The digest is a snapshot, with no history
  of what was flagged when and no way to mark a finding as checked.

## License

MIT.
