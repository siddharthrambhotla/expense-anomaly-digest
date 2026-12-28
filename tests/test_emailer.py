"""Sending: the file adapter and SMTP against a fake server."""
from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date

import expense_digest.emailer as emailer_module
from expense_digest.digest import build_digest
from expense_digest.emailer import ConsoleEmailer, FileEmailer, SMTPEmailer
from expense_digest.models import Digest


def small_digest() -> Digest:
    return Digest(
        period_start=date(2026, 12, 14),
        period_end=date(2026, 12, 20),
        total_spend=100.0,
        total_income=250.0,
        by_category={"Meals": 100.0},
        top_merchants=[("pret a manger", 100.0)],
        findings=[],
        transactions=[],
    )


class FileEmailerTests(unittest.TestCase):
    def test_both_files_are_written(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = FileEmailer(out_dir=folder, business="Kettle & Co").send(small_digest(), "x@y.z")
            self.assertTrue(os.path.isfile(path))
            self.assertTrue(os.path.isfile(os.path.join(folder, "digest.txt")))
            with open(path, encoding="utf-8") as handle:
                self.assertIn("Kettle &amp; Co", handle.read())


class ConsoleEmailerTests(unittest.TestCase):
    def test_it_returns_without_error(self) -> None:
        self.assertEqual(ConsoleEmailer().send(small_digest(), "x@y.z"), "console")


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host: str, port: int, timeout: int = 30) -> None:
        self.host = host
        self.port = port
        self.started_tls = False
        self.logged_in: tuple[str, str] | None = None
        self.sent: list = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *args) -> bool:
        return False

    def starttls(self) -> None:
        self.started_tls = True

    def login(self, user: str, password: str) -> None:
        self.logged_in = (user, password)

    def send_message(self, message) -> None:
        self.sent.append(message)


class SMTPEmailerTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeSMTP.instances = []
        self.original = emailer_module.smtplib.SMTP
        emailer_module.smtplib.SMTP = FakeSMTP

    def tearDown(self) -> None:
        emailer_module.smtplib.SMTP = self.original

    def test_a_multipart_email_is_sent(self) -> None:
        sender = SMTPEmailer(
            host="smtp.example.com",
            port=587,
            user="bot@example.com",
            password="secret",
            sender="digest@example.com",
            business="Kettle & Co",
        )
        result = sender.send(small_digest(), "owner@example.com")
        self.assertEqual(result, "smtp:owner@example.com")

        server = FakeSMTP.instances[0]
        self.assertTrue(server.started_tls)
        self.assertEqual(server.logged_in, ("bot@example.com", "secret"))
        message = server.sent[0]
        self.assertEqual(message["To"], "owner@example.com")
        self.assertIn("weekly digest", message["Subject"])
        body = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("KETTLE & CO", body)
        self.assertTrue(message.is_multipart())

    def test_missing_configuration_is_refused(self) -> None:
        with self.assertRaises(RuntimeError):
            SMTPEmailer(host="", sender="")


class ConfigTests(unittest.TestCase):
    def test_environment_is_read(self) -> None:
        from expense_digest.config import Config

        config = Config.from_env(
            {
                "BUSINESS_NAME": "Kettle & Co",
                "DIGEST_TO": "owner@example.com",
                "SMTP_HOST": "smtp.example.com",
                "DIGEST_FROM": "digest@example.com",
                "PERIOD_DAYS": "14",
            }
        )
        self.assertEqual(config.period_days, 14)
        self.assertEqual(config.validate_smtp(), [])

    def test_missing_smtp_settings_are_reported(self) -> None:
        from expense_digest.config import Config

        problems = Config.from_env({}).validate_smtp()
        self.assertEqual(len(problems), 2)


if __name__ == "__main__":
    unittest.main()
