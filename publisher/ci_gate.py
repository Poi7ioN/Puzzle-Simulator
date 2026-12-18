"""Pure-stdlib CI pre-gate, Telegram unscheduled reminder & paired comment runner."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
from typing import Any

from config import IST_TZ, NY_TZ, QUEUES_DIR
from publisher.telegram_client import TelegramClient


def target_et_date(now_et: datetime | None = None, target_date: date | None = None) -> date:
    """Resolve active posting date: >= 12:00 ET targets tomorrow; < 12:00 ET targets today."""
    if target_date is not None:
        return target_date
    dt_ny = (now_et or datetime.now(NY_TZ)).astimezone(NY_TZ)
    return dt_ny.date() + timedelta(days=1) if dt_ny.hour >= 12 else dt_ny.date()


def build_reminder_status(date_str: str, queues_dir: Path | None = None) -> dict[str, Any]:
    """Check whether date_str already has its active batch scheduled on Meta."""
    qp = Path(queues_dir or QUEUES_DIR) / f"queue_{date_str}.json"
    t_date = date.fromisoformat(date_str)
    default_pub = datetime.combine(t_date, time(8, 0), tzinfo=NY_TZ)

    if not qp.exists():
        first_ist = default_pub.astimezone(IST_TZ)
        return {
            "needs_reminder": True,
            "date_et": date_str,
            "reason": "missing_queue",
            "status_note": "puzzle batch not generated yet",
            "first_et": default_pub.strftime("%I:%M %p %Z"),
            "first_ist": first_ist.strftime("%I:%M %p IST"),
        }

    raw = json.loads(qp.read_text(encoding="utf-8"))
    slots = raw.get("slots", [])
    unscheduled = [
        s for s in slots
        if s.get("status") not in ("UPLOADED", "PUBLISHED", "COMMENTED", "SKIPPED")
    ]
    if not unscheduled:
        return {
            "needs_reminder": False,
            "date_et": date_str,
            "reason": "already_scheduled",
            "status_note": "all active slots already scheduled",
        }

    pub_times = [datetime.fromisoformat(s["publish_at_et"]) for s in unscheduled if s.get("publish_at_et")]
    first_pub = min(pub_times) if pub_times else default_pub
    first_ist = first_pub.astimezone(IST_TZ)
    return {
        "needs_reminder": True,
        "date_et": date_str,
        "reason": "unscheduled_slots",
        "status_note": f"{len(unscheduled)} post(s) built but NOT scheduled yet",
        "first_et": first_pub.strftime("%I:%M %p %Z"),
        "first_ist": first_ist.strftime("%I:%M %p IST"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-stdlib Puzzle Simulator CI pre-gate & Telegram reminder.")
    parser.add_argument("--daily-reminder", action="store_true")
    parser.add_argument("--check-token", action="store_true")
    parser.add_argument("--date", type=str, default=None)
    args = parser.parse_args(argv)

    if args.check_token:
        from publisher.meta_client import MetaClient
        health = MetaClient().get_token_health()
        print("[TOKEN-HEALTH]", health)
        return 0 if health.get("ok") else 1

    if args.daily_reminder:
        t_date = target_et_date(target_date=date.fromisoformat(args.date) if args.date else None)
        d_str = t_date.isoformat()
        info = build_reminder_status(d_str)
        if not info["needs_reminder"]:
            print(f"[REMINDER] {d_str}: already scheduled -> skipping ping.")
            return 0
        msg = (
            f"⏰ Reminder ({d_str}): {info['status_note']}.\n"
            f"Schedule before {info['first_ist']} ({info['first_et']})."
        )
        tg = TelegramClient()
        res = tg.send_message(msg)
        print("[REMINDER]", res)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
