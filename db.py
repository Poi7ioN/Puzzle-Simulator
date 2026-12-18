"""SQLite WAL state store for Puzzle Simulator (posts state machine, cooldowns, metrics)."""

from __future__ import annotations

from contextlib import contextmanager
import datetime as dt
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator

from config import DEFAULT_DB_PATH

_INIT_LOCK = threading.Lock()


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot TEXT NOT NULL,
    engine_id TEXT NOT NULL,
    sub_idea TEXT NOT NULL,
    seed INTEGER NOT NULL,
    topology_fingerprint TEXT NOT NULL,
    question_type TEXT NOT NULL DEFAULT 'which_one',
    correct_key TEXT NOT NULL,
    state TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    spec_json TEXT NOT NULL,
    caption_text TEXT,
    question_png TEXT,
    reel_mp4 TEXT,
    qa_report TEXT,
    fb_photo_id TEXT,
    fb_reel_id TEXT,
    fb_reel_url TEXT,
    fb_comment_id TEXT,
    ig_photo_cid TEXT,
    ig_reel_cid TEXT,
    ig_photo_id TEXT,
    ig_reel_id TEXT,
    scheduled_for TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_posts_state ON posts(state, scheduled_for);
CREATE INDEX IF NOT EXISTS idx_posts_fingerprint ON posts(topology_fingerprint, created_at);

CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fb_post_id TEXT NOT NULL,
    engine_id TEXT NOT NULL,
    horizon_hours INTEGER NOT NULL,
    reach INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    comments INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0,
    captured_at TEXT NOT NULL,
    UNIQUE(fb_post_id, horizon_hours)
);
"""


def init_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    """Initialize SQLite schema with WAL mode."""
    with _INIT_LOCK:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=10.0)
        try:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()
    return db_path


@contextmanager
def get_conn(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Yield a WAL-mode SQLite connection with Row factory and automatic commit/close."""
    if not db_path.exists():
        init_db(db_path)
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def has_recent_fingerprint(
    fingerprint: str,
    *,
    days: int = 60,
    db_path: Path = DEFAULT_DB_PATH,
) -> bool:
    """Return True if a non-rejected topology fingerprint was used within `days` days."""
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).replace(microsecond=0).isoformat()
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1 FROM posts
            WHERE topology_fingerprint = ?
              AND created_at >= ?
              AND state NOT IN ('failed', 'rejected')
            LIMIT 1
            """,
            (fingerprint, cutoff),
        ).fetchone()
    return row is not None


def create_or_get_post(
    *,
    slot: str,
    engine_id: str,
    sub_idea: str,
    seed: int,
    topology_fingerprint: str,
    correct_key: str,
    idempotency_key: str,
    spec: dict[str, Any],
    question_type: str = "which_one",
    scheduled_for: str = "",
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = _utc_now()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO posts(
                slot, engine_id, sub_idea, seed, topology_fingerprint,
                question_type, correct_key, state, idempotency_key,
                spec_json, scheduled_for, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'planned', ?, ?, ?, ?, ?)
            """,
            (
                slot,
                engine_id,
                sub_idea,
                int(seed),
                topology_fingerprint,
                question_type,
                correct_key,
                idempotency_key,
                json.dumps(spec, ensure_ascii=False),
                scheduled_for,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM posts WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        return dict(row)


def update_post_state(
    post_id: int,
    state: str,
    *,
    caption_text: str | None = None,
    question_png: str | None = None,
    reel_mp4: str | None = None,
    qa_report: dict[str, Any] | None = None,
    fb_photo_id: str | None = None,
    fb_reel_id: str | None = None,
    fb_reel_url: str | None = None,
    fb_comment_id: str | None = None,
    ig_photo_cid: str | None = None,
    ig_reel_cid: str | None = None,
    ig_photo_id: str | None = None,
    ig_reel_id: str | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> None:
    valid = {"planned", "rendered", "approved", "uploaded", "published", "failed", "rejected"}
    if state not in valid:
        raise ValueError(f"Invalid post state: {state}")
    now = _utc_now()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE posts SET
                state = ?,
                caption_text = COALESCE(?, caption_text),
                question_png = COALESCE(?, question_png),
                reel_mp4 = COALESCE(?, reel_mp4),
                qa_report = COALESCE(?, qa_report),
                fb_photo_id = COALESCE(?, fb_photo_id),
                fb_reel_id = COALESCE(?, fb_reel_id),
                fb_reel_url = COALESCE(?, fb_reel_url),
                fb_comment_id = COALESCE(?, fb_comment_id),
                ig_photo_cid = COALESCE(?, ig_photo_cid),
                ig_reel_cid = COALESCE(?, ig_reel_cid),
                ig_photo_id = COALESCE(?, ig_photo_id),
                ig_reel_id = COALESCE(?, ig_reel_id),
                updated_at = ?
            WHERE id = ?
            """,
            (
                state,
                caption_text,
                question_png,
                reel_mp4,
                json.dumps(qa_report, ensure_ascii=False) if qa_report is not None else None,
                fb_photo_id,
                fb_reel_id,
                fb_reel_url,
                fb_comment_id,
                ig_photo_cid,
                ig_reel_cid,
                ig_photo_id,
                ig_reel_id,
                now,
                post_id,
            ),
        )
