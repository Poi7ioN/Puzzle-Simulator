"""Pure-stdlib Meta (FB + IG) & Telegram publishing package for Puzzle Simulator."""

from __future__ import annotations

from typing import Any

__all__ = [
    "MetaApiError",
    "MetaClient",
    "TelegramApiError",
    "TelegramClient",
    "load_local_env",
    "write_env_updates",
]


def __getattr__(name: str) -> Any:
    if name in ("MetaApiError", "MetaClient"):
        from publisher import meta_client
        return getattr(meta_client, name)
    if name in ("TelegramApiError", "TelegramClient"):
        from publisher import telegram_client
        return getattr(telegram_client, name)
    if name in ("load_local_env", "write_env_updates"):
        from publisher import env_loader
        return getattr(env_loader, name)
    raise AttributeError(f"module 'publisher' has no attribute {name!r}")
