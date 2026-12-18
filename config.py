"""Core cross-platform configuration for Puzzle Simulator (pure stdlib)."""

from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parent
STATE_DIR = ROOT_DIR / "state"
QUEUES_DIR = STATE_DIR / "queues"
DEFAULT_DB_PATH = STATE_DIR / "puzzle_simulator.db"
OUTPUT_DIR = ROOT_DIR / "output"
CACHE_DIR = ROOT_DIR / "cache"
BRAND_DIR = ROOT_DIR / "Brand"

PAGE_NAME = "Puzzle Simulator"
PAGE_HANDLE = "PuzzleSimulator"

NY_TZ = ZoneInfo("America/New_York")
IST_TZ = ZoneInfo("Asia/Kolkata")

CARD_PORTRAIT_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
REEL_FPS = 60
