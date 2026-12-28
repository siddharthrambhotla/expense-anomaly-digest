"""Sending the digest.

Three adapters, same interface as the reminder agent: the digest code does not
know or care how the page reaches the owner.

    ConsoleEmailer   prints it (demo, tests)
    FileEmailer      writes digest.html and digest.txt to a folder
    SMTPEmailer      sends a multipart email through any SMTP provider
"""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

from .digest import render_html, render_text
from .models import Digest


class ConsoleEmailer:
    def __init__(self, business: str = "Kettle & Co") -> None:
        self.business = business

    def send(self, digest: Digest, to: str) -> str:
        print(render_text(digest, self.business))
        return "console"


class FileEmailer:
    """Writes the digest to disk instead of sending it."""

    def __init__(self, out_dir: str = "out", business: str = "Kettle & Co") -> None:
        self.out_dir = out_dir
        self.business = business

    def send(self, digest: Digest, to: str) -> str:
        os.makedirs(self.out_dir, exist_ok=True)
        html_path = os.path.join(self.out_dir, "digest.html")
        text_path = os.path.join(self.out_dir, "digest.txt")
        with open(html_path, "w", encoding="utf-8") as handle:
            handle.write(render_html(digest, self.business))
        with open(text_path, "w", encoding="utf-8") as handle:
            handle.write(render_text(digest, self.business))
        return html_path


class SMTPEmailer:
    """Env: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, DIGEST_FROM."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        user: str | None = None,
        password: str | None = None,
        sender: str | None = None,
        business: str = "Kettle & Co",
    ) -> None:
        self.host = host or os.environ.get("SMTP_HOST", "")
        self.port = int(port or os.environ.get("SMTP_PORT", "587"))
        self.user = user or os.environ.get("SMTP_USER", "")
        self.password = password or os.environ.get("SMTP_PASSWORD", "")
        self.sender = sender or os.environ.get("DIGEST_FROM", self.user)
        self.business = business
        if not (self.host and self.sender):
            raise RuntimeError(
                "SMTPEmailer needs SMTP_HOST, SMTP_USER, SMTP_PASSWORD and DIGEST_FROM."
            )

    def send(self, digest: Digest, to: str) -> str:
        message = EmailMessage()
        message["Subject"] = (
            f"{self.business} weekly digest: {digest.period_start:%d %b} - "
            f"{digest.period_end:%d %b}"
        )
        message["From"] = self.sender
        message["To"] = to
        message.set_content(render_text(digest, self.business))
        message.add_alternative(render_html(digest, self.business), subtype="html")

        with smtplib.SMTP(self.host, self.port, timeout=30) as smtp:
            smtp.starttls()
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(message)
        return f"smtp:{to}"
