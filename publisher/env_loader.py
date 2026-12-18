"""Zero-dependency .env loader & safe key updater for local runs."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_local_env(env_path: Path | None = None) -> dict[str, str]:
    """Load KEY=VALUE pairs from .env into os.environ without overriding already-set CI vars."""
    p = Path(env_path or (BASE_DIR / ".env"))
    loaded: dict[str, str] = {}
    if not p.exists():
        return loaded
    for raw_line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)
            loaded[key] = val
    return loaded


def write_env_updates(updates: dict[str, str], env_path: Path | None = None) -> Path:
    """Safely update or insert KEY=VALUE entries in local .env while preserving unrelated keys."""
    p = Path(env_path or (BASE_DIR / ".env"))
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    remaining = dict(updates)
    out_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k, _, _ = stripped.partition("=")
            key = k.strip()
            if key in remaining:
                out_lines.append(f"{key}={remaining.pop(key)}")
                continue
        out_lines.append(line)

    for k, v in remaining.items():
        out_lines.append(f"{k}={v}")

    p.write_text("\n".join(out_lines).rstrip() + "\n", encoding="utf-8")
    return p
