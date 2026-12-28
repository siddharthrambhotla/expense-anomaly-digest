# Deploying the weekly digest

The digest is a batch job, not a service. It runs for a few seconds once a week,
reads a folder of exports, sends one email and exits. That makes it cheap to run
anywhere.

## What the owner has to do each week

Download the statement from the bank and drop the CSV into the statements folder.
Everything after that is automatic. Most banks can email a scheduled export, and
the email can be filtered into that folder.

## Option 1: a cron line on any small server

```bash
git clone https://github.com/siddharthrambhotla/expense-anomaly-digest.git
cd expense-anomaly-digest
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
sudo apt-get install -y poppler-utils tesseract-ocr
cp .env.example .env    # fill in SMTP and the folder paths
```

```cron
# every Monday at 08:00
0 8 * * 1 cd /srv/expense-anomaly-digest && .venv/bin/python -m expense_digest.cli run --channel smtp >> /var/log/digest.log 2>&1
```

Cron is the simplest thing that works and it survives reboots. The `.env` file is
not read by cron, so either export the variables in the crontab or use
`env $(cat .env | xargs)`.

## Option 2: Docker

```bash
docker compose up -d --build
```

The `digest` service sleeps until the next Monday 08:00 and sends, then waits for
the following week. `docker compose run --rm once` does a single console run
against the sample data, which is the quickest way to check a configuration.

## Option 3: a GitHub Actions schedule

If the exports land in a private repository, a scheduled workflow can run the
digest on GitHub's machines. It needs the SMTP password as a repository secret.

```yaml
on:
  schedule:
    - cron: "0 2 * * 1"
jobs:
  digest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: sudo apt-get update && sudo apt-get install -y poppler-utils tesseract-ocr
      - run: python -m expense_digest.cli run --channel smtp
        env:
          SMTP_HOST: ${{ secrets.SMTP_HOST }}
          SMTP_USER: ${{ secrets.SMTP_USER }}
          SMTP_PASSWORD: ${{ secrets.SMTP_PASSWORD }}
          DIGEST_FROM: ${{ secrets.DIGEST_FROM }}
          DIGEST_TO: ${{ secrets.DIGEST_TO }}
```

## SMTP

Any provider works. Gmail needs an app password, not the account password. The
sender address has to be allowed by the provider, or the mail lands in spam.

## Checking it worked

The digest prints what it did and exits non-zero on a failure, so the cron log or
the container log is the first place to look. The HTML copy is written to the out
folder on every run, whether or not the email sends, which is useful when SMTP is
the thing that broke.

## What this does not do

No retry if SMTP is down at 08:00; the next week is the next attempt, so run it
from cron with a mail alert on failure if that matters. No storage of past
digests beyond the files it writes. No alerting when a statement file is missing,
which is worth adding if a missed week is expensive.
