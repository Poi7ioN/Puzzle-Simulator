"""Daily orchestrator & engine runner package (PEP 562 lazy exports)."""

from __future__ import annotations

from typing import Any

__all__ = [
    "build_daily_batch",
    "generate_single_engine",
    "remake_pair",
    "schedule_daily_batch",
    "skip_pair",
    "target_queue_date",
]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from orchestrator import daily_orchestrator
        return getattr(daily_orchestrator, name)
    raise AttributeError(f"module 'orchestrator' has no attribute {name!r}")
