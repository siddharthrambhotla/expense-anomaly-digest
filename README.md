# Weekly financial anomaly and expense digest

A small business owner exports a bank or card statement once a week, and this
agent turns it into one page: what was spent, where it went, and the few lines
that deserve a second look. It also reads receipt PDFs and photographs of
receipts, matches them to statement lines, and flags the charges that are wrong
rather than merely large.

I built it for the person who is also the finance department: an e-commerce
seller, a cafe or restaurant owner, a solo founder, a small agency. They do not
want accounting software. They want to know in two minutes whether anything this
week is off.

## Run the demo first

Nothing to install beyond Python 3.10 or newer. No bank connection, no API key,
no email account.

```bash
python3 -m expense_digest.cli demo
```

That reads two months of sample statements for a small Bengaluru
coffee-equipment seller, plus five receipts, prints the digest and writes a
one-page HTML version to `out/digest.html`.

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

## From export to inbox

1. **The export lands.** A CSV from the bank or card, any of the shapes listed
   below, dropped into the statements folder. Most banks can email a scheduled
   export, so nobody has to remember.
2. **The format is detected.** The reader looks at the header row, not the file
   name, and picks a format. Unknown banks fall back to a generic reader that
   looks for a date, a description and an amount or a debit and credit pair.
3. **Signs are normalised.** Every transaction becomes positive for money out and
   negative for money in, whatever the bank thought. Chase writes debits as
   negatives, Monzo splits them into money out and money in, Indian banks use
   separate withdrawal and deposit columns.
4. **Receipts are read and matched.** PDFs go through `pdftotext`, photographs
   through `tesseract`. Each receipt is matched to a statement line by amount,
   then by the nearest date within three days. Leftovers are listed.
5. **Categories are applied.** Rules, checked in order, first match wins. The
   digest can explain any line: `python3 -m expense_digest.cli explain --text "..."`.
6. **The checks run.** Duplicates, category spikes, out of character charges and
   new payees, each with the numbers behind it.
7. **One page goes out.** Plain text for the email body, a single file HTML page
   for the reader who opens it properly.

## Statement formats

Detection is by header. Five real shapes are built in, and the generic reader
covers the rest:

| Format | Columns it looks for |
| --- | --- |
| HDFC Bank (India) | `Date`, `Narration`, `Withdrawal Amt.`, `Deposit Amt.` |
| ICICI Bank (India) | `Transaction Date`, `Transaction Remarks`, `Withdrawal Amount (INR )`, `Deposit Amount (INR )` |
| Axis Bank (India) | `Tran Date`, `PARTICULARS`, `DR`, `CR` |
| Chase (US card) | `Transaction Date`, `Post Date`, `Description`, `Amount`, `Type` |
| Monzo (UK) | `Date`, `Name`, `Money Out`, `Money In` |
| anything else | a date column, a description column, and an amount or a debit and credit pair |

```bash
python3 -m expense_digest.cli formats
```

prints what is recognised and what each sample file in `sample_data/other_formats`
detects as. Amounts cope with `1,240.50`, `Rs. 980`, `(250.00)`, `3200.00 Dr` and
`1,000.00 Cr`. Dates cope with `2026-12-17`, `17/12/2026`, `12/17/2026`,
`17-12-2026` and `17 Dec 2026`.

## Receipts

- **Text files** are read directly.
- **PDFs** go through `pdftotext` (poppler-utils).
- **Photographs and scans** go through `tesseract`.

A receipt whose text cannot be extracted is reported as unreadable, never
silently dropped, because a missing receipt is the thing an accountant asks about
later. The total is the largest candidate amount on the page, which is the rule
that survives two column layouts where an OCR pass puts the amounts in a block of
their own.

## Categories you can explain and edit

`rules/default_rules.json` is a list of regular expressions, categories and a note
about why the rule exists. The first match wins. Your own file, passed as
`RULES_PATH`, is checked before the defaults, so a business can override anything
without touching code:

```json
{"rules": [{"pattern": "kettle\\s*works", "category": "Equipment", "note": "our roaster"}]}
```

```bash
python3 -m expense_digest.cli explain --text "CARTON HOUSE WHOLESALE INVOICE"
```

prints the category, the pattern that matched and the note, so a wrong category is
a one line fix rather than a mystery.

## What it checks

**Duplicate charges.** Same merchant, same amount, within four days. Usually a
double submit, and the most expensive thing on the page when it is real.

**A category running hot.** This period against the run rate of every earlier
statement, scaled to the length of the period. Monthly bills such as rent and
taxes are shown but never flagged, because they always look like a spike in a
weekly view.

**A charge out of character.** Three times what that merchant usually bills, on a
merchant with at least three charges of history.

**A new payee with real money on it.** A merchant that appears for the first time,
above a threshold. Either a legitimate new supplier or a card being used without
permission.

Every finding carries a severity, the numbers behind it and the transactions that
produced it.

## Sending it every week

Three ways, and all three are in the repo:

```bash
# one run, right now
python3 -m expense_digest.cli run --statements ./statements --receipts ./receipts --channel smtp

# a process that sleeps until Monday 08:00 and sends
python3 -m expense_digest.cli schedule --weekday mon --at 08:00 --channel smtp

# what the next run would be
python3 -m expense_digest.cli schedule --weekday mon --at 08:00 --once
```

`--channel file` writes `out/digest.html` and `out/digest.txt`, `console` prints,
`smtp` sends a multipart email with the plain text body and the HTML page. Any
SMTP provider works, including a Gmail app password.

`docker compose up -d --build` starts the weekly scheduler container with the
statement and receipt folders mounted from the host. `deploy.md` has the cron
line, the Docker setup, a GitHub Actions schedule and the SMTP notes.

## Architecture

```
parsers/          statements.py   CSV rows into transactions, signs normalised
                  detect.py       which bank wrote this, by header
                  amounts.py      amounts and dates, in every shape banks use
                  receipts.py     text, PDF and OCR receipts, matched to lines
categorize.py     rules engine, explainable, user editable
anomalies.py      duplicates, spikes, out of character charges, new payees
digest.py         the numbers, and the one page text and HTML renderers
emailer.py        console, file and SMTP senders
schedule.py       next run time, and a loop that sleeps until then
cli.py            demo, run, formats, explain, schedule
```

Two decisions worth knowing if you extend it:

- **Parsing is three steps, not one.** Amounts, detection and the statement reader
  are separate because the failures are separate. A new bank is one entry in
  `FORMATS`, not a new parser.
- **The baseline is the run rate, not last week.** Comparing a week with the
  single week before it flags everything that happens to be monthly. Comparing it
  with the average of all earlier statements, scaled to seven days, flags what
  actually changed.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

80 tests on the standard library alone. What they cover:

- amounts and dates in every format the reader claims to accept
- detection of all five real formats, a preamble before the header, and the
  generic fallback
- one parsing test per bank, including Chase's inverted signs and Monzo's two
  money columns
- the rules engine: defaults, a user file that overrides them, the explanation,
  uncategorised lines
- every anomaly check, with fixtures that should flag and fixtures that must not,
  including the monthly bill case and the small amount case
- receipts: text, PDF through pdftotext, a photograph through tesseract, the
  largest number rule, and the unreadable path when the tools are missing
- matching receipts to statement lines, including the leftover case
- the digest totals, the finding shapes, both renderers, the empty statement case
- the scheduler: same day, same time already gone, next weekday, full weekday
  names, an unknown weekday, and the sleep loop with a fake clock
- the emailers: file output, and a multipart SMTP message against a fake server
- configuration from the environment

CI runs the suite on Python 3.10 and 3.12, installs `poppler-utils` and
`tesseract-ocr` so the receipt tests really run, and then runs the demo.

## What I have not built yet

- **No bank connection.** It reads exported CSV files. There is no Plaid, Setu,
  Yodlee or direct bank API, so someone has to download the export. Scheduled
  email exports are the intended workaround.
- **No accounting system sync.** Nothing writes to Tally, Zoho Books, QuickBooks
  or Xero. Categories here are the agent's own, not a chart of accounts.
- **OCR is only as good as the photograph.** A crumpled receipt in bad light will
  be unreadable, and the digest says so rather than guessing.
- **Multi-currency is stored, not converted.** Each transaction keeps its currency
  code, but totals add them together without an exchange rate, which is only
  correct for a single-currency business. The Monzo sample is GBP and is read
  correctly, but it is not converted.
- **No forecasting or budgets.** It reports what happened, not what should happen.
- **Categories need a first pass.** Most of a normal statement is recognised; the
  rest lands in Uncategorised and needs a rule.
- **No history beyond the files.** Each run is a snapshot. There is no record of
  what was flagged when, and no way to mark a finding as checked.
- **No multi-company view.** One business, one set of folders.
- **A failed send is not retried.** If SMTP is down at 08:00 the next attempt is
  next week, so run it from cron with an alert on failure if a missed week
  matters.

## License

MIT.
