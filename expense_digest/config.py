"""Configuration from the environment, in one place."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Config:
    statements_dir: str = "sample_data/statements"
    receipts_dir: str = "sample_data/receipts"
    out_dir: str = "out"
    business_name: str = "Kettle & Co"
    period_days: int = 7
    currency: str = "INR"
    rules_path: str = ""
    recipient: str = "owner@example.com"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    sender: str = ""
    schedule_weekday: str = "mon"
    schedule_time: str = "08:00"

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Config":
        env = env if env is not None else os.environ
        return cls(
            statements_dir=env.get("STATEMENTS_DIR", "sample_data/statements"),
            receipts_dir=env.get("RECEIPTS_DIR", "sample_data/receipts"),
            out_dir=env.get("OUT_DIR", "out"),
            business_name=env.get("BUSINESS_NAME", "Kettle & Co"),
            period_days=int(env.get("PERIOD_DAYS", "7")),
            currency=env.get("CURRENCY", "INR"),
            rules_path=env.get("RULES_PATH", ""),
            recipient=env.get("DIGEST_TO", "owner@example.com"),
            smtp_host=env.get("SMTP_HOST", ""),
            smtp_port=int(env.get("SMTP_PORT", "587")),
            smtp_user=env.get("SMTP_USER", ""),
            smtp_password=env.get("SMTP_PASSWORD", ""),
            sender=env.get("DIGEST_FROM", ""),
            schedule_weekday=env.get("SCHEDULE_WEEKDAY", "mon"),
            schedule_time=env.get("SCHEDULE_TIME", "08:00"),
        )

    def validate_smtp(self) -> list[str]:
        problems = []
        if not self.smtp_host:
            problems.append("SMTP_HOST is not set")
        if not self.sender:
            problems.append("DIGEST_FROM is not set")
        if not self.recipient:
            problems.append("DIGEST_TO is not set")
        return problems
