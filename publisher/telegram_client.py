"""Pure-stdlib unified Telegram notification client ([Puzzle Simulator] channel prefix)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from publisher.env_loader import load_local_env
from publisher.meta_client import HttpResponse, HttpTransport, default_urllib_transport, encode_multipart


class TelegramApiError(RuntimeError):
    """Raised when Telegram Bot API returns an error."""


class TelegramClient:
    """Lightweight Telegram notifier sharing the single owner bot/chat."""

    def __init__(
        self,
        bot_token: str | None = None,
        chat_id: str | None = None,
        *,
        brand_prefix: str = "[Puzzle Simulator]",
        transport: HttpTransport | None = None,
    ):
        load_local_env()
        self.bot_token = (bot_token if bot_token is not None else os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
        self.chat_id = str(chat_id if chat_id is not None else os.getenv("TELEGRAM_CHAT_ID", "")).strip()
        self.brand_prefix = brand_prefix.strip()
        self.transport = transport or default_urllib_transport

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def _call(
        self,
        method_name: str,
        payload: dict[str, Any] | None = None,
        files: dict[str, Path] | None = None,
    ) -> dict[str, Any]:
        if not self.bot_token:
            raise TelegramApiError("Missing TELEGRAM_BOT_TOKEN.")
        url = f"https://api.telegram.org/bot{self.bot_token}/{method_name}"

        headers: dict[str, str] = {}
        body: bytes
        if files:
            fields = {
                k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v))
                for k, v in (payload or {}).items()
                if v is not None
            }
            body, ctype = encode_multipart(fields, files)
            headers["Content-Type"] = ctype
        else:
            body = json.dumps(payload or {}).encode("utf-8")
            headers["Content-Type"] = "application/json"

        resp: HttpResponse = self.transport("POST", url, headers, body)
        try:
            data = json.loads(resp.body.decode("utf-8") or "{}")
        except Exception as exc:
            raise TelegramApiError(f"Non-JSON Telegram response ({resp.status})") from exc

        if not data.get("ok"):
            raise TelegramApiError(f"Telegram API error: {data}")
        return data

    def send_message(self, text: str, *, reply_markup: dict[str, Any] | None = None) -> dict[str, Any]:
        prefixed = f"{self.brand_prefix} {text}".strip() if self.brand_prefix and not text.startswith(self.brand_prefix) else text
        if not self.is_configured():
            return {"dry_run": True, "text": prefixed}
        payload: dict[str, Any] = {
            "chat_id": self.chat_id,
            "text": prefixed,
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self._call("sendMessage", payload)

    def send_photo(self, photo_path: Path, caption: str = "") -> dict[str, Any]:
        prefixed = f"{self.brand_prefix} {caption}".strip() if self.brand_prefix and caption and not caption.startswith(self.brand_prefix) else caption
        if not self.is_configured():
            return {"dry_run": True, "photo": str(photo_path), "caption": prefixed}
        return self._call(
            "sendPhoto",
            payload={"chat_id": self.chat_id, "caption": prefixed[:1024]},
            files={"photo": Path(photo_path)},
        )

    def send_video(self, video_path: Path, caption: str = "") -> dict[str, Any]:
        prefixed = f"{self.brand_prefix} {caption}".strip() if self.brand_prefix and caption and not caption.startswith(self.brand_prefix) else caption
        if not self.is_configured():
            return {"dry_run": True, "video": str(video_path), "caption": prefixed}
        return self._call(
            "sendVideo",
            payload={"chat_id": self.chat_id, "caption": prefixed[:1024], "supports_streaming": "true"},
            files={"video": Path(video_path)},
        )
