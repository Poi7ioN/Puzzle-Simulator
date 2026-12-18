"""Crash-safe Meta Graph API v21.0 Client for Puzzle Simulator (FB Photos/Reels/Comments + IG)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import json
import mimetypes
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import uuid

from config import NY_TZ
from publisher.env_loader import load_local_env
from shared.compliance import assert_compliant_caption, assert_compliant_comment

DEFAULT_GRAPH_VERSION = "v21.0"
MIN_SCHEDULE_LEAD_SEC = 10 * 60
MAX_FEED_SCHEDULE_DAYS = 75
MAX_REEL_SCHEDULE_DAYS = 29


class MetaApiError(RuntimeError):
    """Raised when Meta Graph API returns an error payload."""

    def __init__(self, message: str, *, code: int | None = None, subcode: int | None = None, raw: Any = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.raw = raw


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes


HttpTransport = Callable[[str, str, dict[str, str], bytes | None], HttpResponse]


def default_urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> HttpResponse:
    req = urllib.request.Request(url=url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return HttpResponse(status=int(getattr(resp, "status", 200)), body=resp.read())
    except urllib.error.HTTPError as err:
        return HttpResponse(status=int(err.code), body=err.read())


def to_meta_unix_timestamp(dt_val: datetime | str) -> int:
    """Convert any aware/ET datetime or ISO string cleanly into UTC epoch seconds."""
    parsed = datetime.fromisoformat(dt_val) if isinstance(dt_val, str) else dt_val
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=NY_TZ)
    return int(parsed.astimezone(timezone.utc).timestamp())


def validate_scheduled_time(
    scheduled_time: datetime | str | int,
    *,
    now_utc: datetime | None = None,
    is_reel: bool = False,
) -> int:
    """Verify Meta scheduling window (>= 10 min ahead, <= 29d for Reels or <= 75d for feed)."""
    ts = int(scheduled_time) if isinstance(scheduled_time, int) else to_meta_unix_timestamp(scheduled_time)
    now_ts = int((now_utc or datetime.now(timezone.utc)).timestamp())
    delta = ts - now_ts
    if delta < MIN_SCHEDULE_LEAD_SEC:
        raise ValueError(f"scheduled_publish_time {ts} is only {delta}s ahead (< {MIN_SCHEDULE_LEAD_SEC}s minimum)")
    max_days = MAX_REEL_SCHEDULE_DAYS if is_reel else MAX_FEED_SCHEDULE_DAYS
    if delta > max_days * 86400:
        raise ValueError(f"scheduled_publish_time exceeds {max_days} day Meta cap ({delta / 86400:.1f}d)")
    return ts


def encode_multipart(fields: dict[str, str], files: dict[str, Path]) -> tuple[bytes, str]:
    boundary = f"----PuzzleSimulatorBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                f"{v}\r\n"
            ).encode("utf-8")
        )
    for field_name, path in files.items():
        p = Path(path)
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field_name}"; filename="{p.name}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(p.read_bytes())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def png_to_jpeg_bytes(image_path: Path | str, *, quality: int = 94) -> bytes:
    """Convert any local image (PNG/WebP/JPG) to RGB JPEG bytes required by Instagram image_url."""
    p = Path(image_path)
    raw = p.read_bytes()
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            rgb = im.convert("RGB")
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True)
            return buf.getvalue()
    except OSError:
        return raw


class MetaClient:
    """Facebook Page + Instagram Business Graph API, Comments & Insights client."""

    def __init__(
        self,
        page_id: str | None = None,
        page_token: str | None = None,
        ig_business_id: str | None = None,
        *,
        imgbb_api_key: str | None = None,
        graph_version: str | None = None,
        publish_enabled: bool | None = None,
        transport: HttpTransport | None = None,
    ):
        load_local_env()
        self.page_id = (page_id if page_id is not None else os.getenv("META_PAGE_ID", "")).strip()
        self.page_token = (page_token if page_token is not None else os.getenv("META_PAGE_TOKEN", "")).strip()
        self.ig_business_id = (ig_business_id if ig_business_id is not None else os.getenv("IG_BUSINESS_ID", "")).strip()
        self.imgbb_api_key = (imgbb_api_key if imgbb_api_key is not None else os.getenv("IMGBB_API_KEY", "")).strip()
        self.graph_version = (graph_version or os.getenv("META_GRAPH_VERSION", DEFAULT_GRAPH_VERSION)).strip()
        if publish_enabled is None:
            self.publish_enabled = os.getenv("PUBLISH_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
        else:
            self.publish_enabled = bool(publish_enabled)
        self.transport = transport or default_urllib_transport

    def _base(self, edge: str) -> str:
        return f"https://graph.facebook.com/{self.graph_version}/{edge.lstrip('/')}"

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        form_data: dict[str, Any] | None = None,
        files: dict[str, Path] | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        tok = self.page_token if token is None else token
        query: dict[str, str] = {k: str(v) for k, v in (params or {}).items() if v is not None}
        if tok:
            query["access_token"] = tok

        full_url = url if not query else f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(query)}"
        headers: dict[str, str] = {}
        body: bytes | None = None
        if files:
            str_fields = {k: str(v) for k, v in (form_data or {}).items() if v is not None}
            body, ctype = encode_multipart(str_fields, files)
            headers["Content-Type"] = ctype
        elif form_data is not None:
            encoded = {
                k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v))
                for k, v in form_data.items()
                if v is not None
            }
            body = urllib.parse.urlencode(encoded).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        resp = self.transport(method, full_url, headers, body)
        try:
            payload = json.loads(resp.body.decode("utf-8") or "{}")
        except Exception as exc:
            raise MetaApiError(f"Non-JSON response ({resp.status}) from {url}: {resp.body[:200]!r}") from exc

        if resp.status >= 400 or "error" in payload:
            err = payload.get("error", {}) if isinstance(payload, dict) else {}
            raise MetaApiError(
                err.get("message") or f"Meta HTTP {resp.status}",
                code=err.get("code"),
                subcode=err.get("error_subcode"),
                raw=payload,
            )
        return payload

    def _require_credentials(self) -> None:
        if not self.page_id or not self.page_token:
            raise MetaApiError("Missing META_PAGE_ID or META_PAGE_TOKEN.")

    def _require_ig_credentials(self) -> None:
        if not self.ig_business_id or not self.page_token:
            raise MetaApiError("Missing IG_BUSINESS_ID or META_PAGE_TOKEN.")

    # ------------------------------------------------------------------
    # Token Health & Reconciliation
    # ------------------------------------------------------------------
    def get_token_health(self) -> dict[str, Any]:
        """Call GET /me to detect invalid/revoked tokens (Error 190)."""
        if not self.page_token:
            return {"ok": False, "code": None, "error": "META_PAGE_TOKEN is empty"}
        try:
            res = self._request_json("GET", self._base("me"), params={"fields": "id,name"})
            return {"ok": True, "id": res.get("id"), "name": res.get("name")}
        except MetaApiError as exc:
            return {"ok": False, "code": exc.code, "error": str(exc)}

    def list_recent_posts(self, limit: int = 50) -> list[dict[str, Any]]:
        self._require_credentials()
        res = self._request_json(
            "GET",
            self._base(f"{self.page_id}/feed"),
            params={"fields": "id,message,created_time,permalink_url,is_published", "limit": limit},
        )
        return list(res.get("data", []))

    def list_scheduled_posts(self, limit: int = 100) -> list[dict[str, Any]]:
        self._require_credentials()
        res = self._request_json(
            "GET",
            self._base(f"{self.page_id}/scheduled_posts"),
            params={"fields": "id,message,scheduled_publish_time,created_time,permalink_url", "limit": limit},
        )
        return list(res.get("data", []))

    def find_existing_post(self, message: str, scheduled_ts: int | None = None) -> dict[str, Any] | None:
        norm_head = " ".join(message.strip().split())[:110].lower()
        if not norm_head:
            return None
        for source_name, fetcher in (("feed", self.list_recent_posts), ("scheduled", self.list_scheduled_posts)):
            try:
                rows = fetcher()
            except MetaApiError:
                continue
            for row in rows:
                msg = " ".join(str(row.get("message", "")).strip().split())[:110].lower()
                if msg == norm_head:
                    if scheduled_ts is not None and row.get("scheduled_publish_time"):
                        if abs(int(row["scheduled_publish_time"]) - int(scheduled_ts)) > 3600:
                            continue
                    return {**row, "_source": source_name}
        return None

    # ------------------------------------------------------------------
    # Facebook Publishing (Photos, Reels, Comments)
    # ------------------------------------------------------------------
    def publish_photo(
        self,
        image_path: Path | str,
        caption: str,
        *,
        published: bool = True,
        scheduled_publish_time: datetime | str | int | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        assert_compliant_caption(caption)
        p = Path(image_path)
        sched_ts: int | None = None
        if scheduled_publish_time is not None:
            sched_ts = validate_scheduled_time(scheduled_publish_time, now_utc=now_utc, is_reel=False)
            published = False

        if not self.publish_enabled:
            return {"dry_run": True, "kind": "photo", "id": f"dry_photo_{p.stem}", "scheduled_publish_time": sched_ts}

        self._require_credentials()
        if published or sched_ts is not None:
            existing = self.find_existing_post(caption, scheduled_ts=sched_ts)
            if existing:
                return {**existing, "reconciled": True}

        form: dict[str, Any] = {
            "caption": caption,
            "published": "true" if published else "false",
        }
        if sched_ts is not None:
            form["scheduled_publish_time"] = sched_ts

        res = self._request_json("POST", self._base(f"{self.page_id}/photos"), form_data=form, files={"source": p})
        post_id = res.get("post_id") or res.get("id")
        return {"id": post_id, "photo_id": res.get("id"), "scheduled_publish_time": sched_ts}

    def publish_reel(
        self,
        video_path: Path | str,
        caption: str,
        *,
        scheduled_publish_time: datetime | str | int | None = None,
        now_utc: datetime | None = None,
        existing_video_id: str | None = None,
        on_video_started: Callable[[str], None] | None = None,
        poll_permalink: bool = False,
        max_poll_attempts: int = 5,
    ) -> dict[str, Any]:
        """3-step Facebook Page Reels upload: start -> rupload binary -> finish."""
        assert_compliant_caption(caption)
        vp = Path(video_path)
        sched_ts: int | None = None
        if scheduled_publish_time is not None:
            sched_ts = validate_scheduled_time(scheduled_publish_time, now_utc=now_utc, is_reel=True)

        if not self.publish_enabled:
            return {"dry_run": True, "kind": "reel", "id": f"dry_reel_{vp.stem}", "video_id": f"dry_vid_{vp.stem}", "scheduled_publish_time": sched_ts}

        self._require_credentials()
        existing = self.find_existing_post(caption, scheduled_ts=sched_ts)
        if existing:
            return {**existing, "reconciled": True}

        video_id = existing_video_id
        if not video_id:
            start_res = self._request_json(
                "POST",
                self._base(f"{self.page_id}/video_reels"),
                form_data={"upload_phase": "start"},
            )
            video_id = str(start_res["video_id"])
            upload_url = str(start_res.get("upload_url", f"https://rupload.facebook.com/video-upload/{self.graph_version}/{video_id}"))
            if on_video_started is not None:
                on_video_started(video_id)
        else:
            upload_url = f"https://rupload.facebook.com/video-upload/{self.graph_version}/{video_id}"

        video_bytes = vp.read_bytes()
        up_headers = {
            "Authorization": f"OAuth {self.page_token}",
            "offset": "0",
            "file_size": str(len(video_bytes)),
            "Content-Type": "application/octet-stream",
        }
        up_resp = self.transport("POST", upload_url, up_headers, video_bytes)
        if up_resp.status >= 400:
            raise MetaApiError(f"Reel binary upload failed ({up_resp.status}): {up_resp.body[:200]!r}")

        finish_form: dict[str, Any] = {
            "upload_phase": "finish",
            "video_id": video_id,
            "description": caption,
            "video_state": "SCHEDULED" if sched_ts is not None else "PUBLISHED",
        }
        if sched_ts is not None:
            finish_form["scheduled_publish_time"] = sched_ts

        finish_res = self._request_json("POST", self._base(f"{self.page_id}/video_reels"), form_data=finish_form)
        permalink: str | None = None
        if poll_permalink and sched_ts is None:
            permalink = self.fetch_video_permalink(video_id, max_attempts=max_poll_attempts)

        return {
            "id": finish_res.get("post_id") or video_id,
            "video_id": video_id,
            "permalink_url": permalink,
            "scheduled_publish_time": sched_ts,
            "success": bool(finish_res.get("success", True)),
        }

    def fetch_video_permalink(self, video_id: str, max_attempts: int = 5, sleep_sec: float = 1.0) -> str | None:
        self._require_credentials()
        for attempt in range(max_attempts):
            res = self._request_json("GET", self._base(video_id), params={"fields": "permalink_url,status"})
            link = res.get("permalink_url")
            if link:
                return f"https://www.facebook.com{link}" if str(link).startswith("/") else str(link)
            if attempt + 1 < max_attempts:
                time.sleep(sleep_sec)
        return None

    def post_comment(self, post_id: str, message: str) -> dict[str, Any]:
        assert_compliant_comment(message)
        if not self.publish_enabled:
            return {"dry_run": True, "kind": "comment", "post_id": post_id, "id": f"dry_cmt_{post_id}"}
        self._require_credentials()
        return self._request_json("POST", self._base(f"{post_id}/comments"), form_data={"message": message})

    def list_post_comments(self, post_id: str, limit: int = 50) -> list[dict[str, Any]]:
        self._require_credentials()
        res = self._request_json(
            "GET",
            self._base(f"{post_id}/comments"),
            params={"fields": "id,message,from,created_time,is_hidden", "limit": limit},
        )
        return list(res.get("data", []))

    def delete_post(self, post_id: str) -> dict[str, Any]:
        if not self.publish_enabled:
            return {"dry_run": True, "deleted": post_id}
        self._require_credentials()
        return self._request_json("DELETE", self._base(post_id))

    # ------------------------------------------------------------------
    # Instagram Business Publishing & Comments
    # ------------------------------------------------------------------
    def _upload_imgbb(self, jpg_bytes: bytes, expiration: int) -> str:
        if not self.imgbb_api_key:
            raise MetaApiError("Missing IMGBB_API_KEY")
        payload = {
            "key": self.imgbb_api_key,
            "image": base64.b64encode(jpg_bytes).decode("ascii"),
            "expiration": str(expiration),
        }
        res = self._request_json("POST", "https://api.imgbb.com/1/upload", form_data=payload, token="")
        data = res.get("data") or {}
        url = str(data.get("url", "") or data.get("display_url", "")).strip()
        if not url:
            raise MetaApiError(f"ImgBB upload succeeded without public URL: {res}")
        return url

    def _upload_fb_temp_photo(self, jpg_bytes: bytes) -> tuple[str, str]:
        """Fallback transient HTTPS JPEG host using an unpublished FB Page photo (zero 3rd-party dependency)."""
        self._require_credentials()
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
            tf.write(jpg_bytes)
            tmp_path = Path(tf.name)
        try:
            up = self._request_json(
                "POST",
                self._base(f"{self.page_id}/photos"),
                form_data={"published": "false"},
                files={"source": tmp_path},
            )
        finally:
            tmp_path.unlink(missing_ok=True)
        photo_id = str(up.get("id", "")).strip()
        if not photo_id:
            raise MetaApiError(f"Temp FB photo upload failed: {up}")
        meta = self._request_json("GET", self._base(photo_id), params={"fields": "images"})
        images = meta.get("images") or []
        if not images or not images[0].get("source"):
            try:
                self.delete_post(photo_id)
            except Exception:
                pass
            raise MetaApiError(f"Temp FB photo returned no source URL: {meta}")
        return str(images[0]["source"]), photo_id

    def stage_image_for_ig(self, image_path: Path | str, *, expiration: int = 600) -> str:
        """Convert PNG/JPG to JPEG bytes and upload transiently (ImgBB primary, temp FB photo fallback)."""
        url, _ = self._stage_image_with_cleanup(image_path, expiration=expiration)
        return url

    def _stage_image_with_cleanup(self, image_path: Path | str, *, expiration: int = 600) -> tuple[str, str | None]:
        jpg_bytes = png_to_jpeg_bytes(image_path)
        errors: list[str] = []
        if self.imgbb_api_key:
            try:
                return self._upload_imgbb(jpg_bytes, expiration), None
            except Exception as exc:
                errors.append(f"imgbb: {exc}")
        if self.page_id and self.page_token:
            try:
                return self._upload_fb_temp_photo(jpg_bytes)
            except Exception as exc:
                errors.append(f"fb_temp: {exc}")
        raise MetaApiError("All IG image staging hosts failed: " + " | ".join(errors))

    def get_ig_container_status(self, creation_id: str) -> str:
        self._require_ig_credentials()
        res = self._request_json("GET", self._base(creation_id), params={"fields": "id,status_code,status"})
        return str(res.get("status_code") or "FINISHED").upper()

    def wait_for_ig_container(self, creation_id: str, *, max_attempts: int = 18, sleep_sec: float = 2.0) -> str:
        for attempt in range(max_attempts):
            st = self.get_ig_container_status(creation_id)
            if st in ("FINISHED", "PUBLISHED"):
                return st
            if st in ("ERROR", "EXPIRED"):
                raise MetaApiError(f"Instagram container {creation_id} entered terminal state: {st}")
            if attempt + 1 < max_attempts:
                time.sleep(sleep_sec)
        raise MetaApiError(f"Instagram container {creation_id} timed out waiting for FINISHED state")

    def create_ig_image_container(
        self,
        image_path: Path | str,
        caption: str = "",
        *,
        image_url: str | None = None,
    ) -> str:
        assert_compliant_caption(caption)
        self._require_ig_credentials()
        temp_fb_photo_id: str | None = None
        if image_url:
            public_url = image_url
        else:
            public_url, temp_fb_photo_id = self._stage_image_with_cleanup(image_path)
        try:
            res = self._request_json(
                "POST",
                self._base(f"{self.ig_business_id}/media"),
                form_data={"image_url": public_url, "caption": caption},
            )
            cid = str(res.get("id", "")).strip()
            if not cid:
                raise MetaApiError(f"IG image container failed: {res}")
            if temp_fb_photo_id:
                self.wait_for_ig_container(cid, max_attempts=12, sleep_sec=1.5)
            return cid
        finally:
            if temp_fb_photo_id:
                try:
                    self.delete_post(temp_fb_photo_id)
                except Exception:
                    pass

    def create_ig_reel_container(
        self,
        video_path: Path | str,
        caption: str,
        *,
        share_to_feed: bool = True,
        on_container_started: Callable[[str], None] | None = None,
    ) -> str:
        assert_compliant_caption(caption)
        vp = Path(video_path)
        self._require_ig_credentials()
        start_res = self._request_json(
            "POST",
            self._base(f"{self.ig_business_id}/media"),
            form_data={
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": caption,
                "share_to_feed": "true" if share_to_feed else "false",
            },
        )
        creation_id = str(start_res.get("id", "")).strip()
        upload_url = str(
            start_res.get("uri")
            or f"https://rupload.facebook.com/ig-api-upload/{self.graph_version}/{creation_id}"
        )
        if not creation_id:
            raise MetaApiError(f"IG Reel start failed: {start_res}")
        if on_container_started is not None:
            on_container_started(creation_id)

        video_bytes = vp.read_bytes()
        up_headers = {
            "Authorization": f"OAuth {self.page_token}",
            "offset": "0",
            "file_size": str(len(video_bytes)),
            "Content-Type": "application/octet-stream",
        }
        up_resp = self.transport("POST", upload_url, up_headers, video_bytes)
        if up_resp.status >= 400:
            raise MetaApiError(f"IG Reel binary upload failed ({up_resp.status}): {up_resp.body[:200]!r}")

        self.wait_for_ig_container(creation_id, max_attempts=24, sleep_sec=2.5)
        return creation_id

    def publish_ig_container(self, creation_id: str) -> dict[str, Any]:
        if not self.publish_enabled:
            return {"dry_run": True, "id": f"dry_ig_media_{creation_id}", "creation_id": creation_id}
        self._require_ig_credentials()
        res = self._request_json(
            "POST",
            self._base(f"{self.ig_business_id}/media_publish"),
            form_data={"creation_id": creation_id},
        )
        return {"id": str(res.get("id", "")), "creation_id": creation_id}

    def fetch_ig_permalink(self, ig_media_id: str, max_attempts: int = 3, sleep_sec: float = 1.0) -> str | None:
        self._require_ig_credentials()
        for attempt in range(max_attempts):
            res = self._request_json("GET", self._base(ig_media_id), params={"fields": "id,permalink"})
            link = res.get("permalink")
            if link:
                return str(link)
            if attempt + 1 < max_attempts:
                time.sleep(sleep_sec)
        return None

    def publish_ig_photo(
        self,
        image_path: Path | str,
        caption: str,
        *,
        publish_now: bool = True,
        poll_permalink: bool = False,
    ) -> dict[str, Any]:
        assert_compliant_caption(caption)
        p = Path(image_path)
        if not self.publish_enabled:
            return {"dry_run": True, "kind": "ig_photo", "id": f"dry_ig_photo_{p.stem}", "creation_id": f"dry_cid_{p.stem}"}
        cid = self.create_ig_image_container(p, caption)
        self.wait_for_ig_container(cid, max_attempts=10, sleep_sec=1.0)
        if not publish_now:
            return {"creation_id": cid, "status": "CONTAINER_READY"}
        pub = self.publish_ig_container(cid)
        if poll_permalink and pub.get("id"):
            pub["permalink"] = self.fetch_ig_permalink(pub["id"], max_attempts=3)
        return pub

    def publish_ig_reel(
        self,
        video_path: Path | str,
        caption: str,
        *,
        publish_now: bool = True,
        existing_container_id: str | None = None,
        on_container_started: Callable[[str], None] | None = None,
        poll_permalink: bool = False,
    ) -> dict[str, Any]:
        assert_compliant_caption(caption)
        vp = Path(video_path)
        if not self.publish_enabled:
            return {"dry_run": True, "kind": "ig_reel", "id": f"dry_ig_reel_{vp.stem}", "creation_id": f"dry_cid_{vp.stem}"}
        cid = existing_container_id or self.create_ig_reel_container(vp, caption, on_container_started=on_container_started)
        if not publish_now:
            return {"creation_id": cid, "status": "CONTAINER_READY"}
        self.wait_for_ig_container(cid, max_attempts=12, sleep_sec=2.0)
        pub = self.publish_ig_container(cid)
        if poll_permalink and pub.get("id"):
            pub["permalink"] = self.fetch_ig_permalink(pub["id"], max_attempts=4, sleep_sec=1.5)
        return pub

    def list_recent_ig_media(self, limit: int = 20) -> list[dict[str, Any]]:
        self._require_ig_credentials()
        res = self._request_json(
            "GET",
            self._base(f"{self.ig_business_id}/media"),
            params={"fields": "id,caption,media_type,permalink,timestamp", "limit": limit},
        )
        return list(res.get("data", []))

    def list_ig_comments(self, ig_media_id: str, limit: int = 50) -> list[dict[str, Any]]:
        self._require_ig_credentials()
        res = self._request_json(
            "GET",
            self._base(f"{ig_media_id}/comments"),
            params={"fields": "id,text,username,timestamp,hidden,from", "limit": limit},
        )
        return list(res.get("data", []))

    def post_ig_comment(self, ig_media_id: str, message: str) -> dict[str, Any]:
        assert_compliant_comment(message)
        if not self.publish_enabled:
            return {"dry_run": True, "kind": "ig_comment", "media_id": ig_media_id, "id": f"dry_ig_cmt_{ig_media_id}"}
        self._require_ig_credentials()
        return self._request_json("POST", self._base(f"{ig_media_id}/comments"), form_data={"message": message})

    def hide_ig_comment(self, ig_comment_id: str, hide: bool = True) -> dict[str, Any]:
        if not self.publish_enabled:
            return {"dry_run": True, "ig_comment_id": ig_comment_id, "hide": hide}
        self._require_ig_credentials()
        return self._request_json(
            "POST",
            self._base(ig_comment_id),
            form_data={"hide": "true" if hide else "false"},
        )

    def delete_ig_media(self, ig_media_id: str) -> dict[str, Any]:
        if not self.publish_enabled:
            return {"dry_run": True, "deleted_ig_media": ig_media_id}
        self._require_ig_credentials()
        return self._request_json("DELETE", self._base(ig_media_id))

    def get_post_insights(self, post_id: str) -> dict[str, Any]:
        self._require_credentials()
        out: dict[str, Any] = {"post_id": post_id}
        try:
            post_meta = self._request_json(
                "GET",
                self._base(post_id),
                params={"fields": "id,created_time,permalink_url,shares,comments.summary(true),reactions.summary(true)"},
            )
            out["shares"] = int((post_meta.get("shares") or {}).get("count", 0))
            out["comments"] = int(((post_meta.get("comments") or {}).get("summary") or {}).get("total_count", 0))
            out["reactions"] = int(((post_meta.get("reactions") or {}).get("summary") or {}).get("total_count", 0))
            out["permalink_url"] = post_meta.get("permalink_url")
        except MetaApiError as exc:
            out["meta_error"] = str(exc)

        try:
            ins = self._request_json(
                "GET",
                self._base(f"{post_id}/insights"),
                params={"metric": "post_impressions_unique,post_clicks"},
            )
            for row in ins.get("data", []):
                vals = row.get("values") or []
                if vals:
                    out[str(row.get("name"))] = vals[0].get("value")
        except MetaApiError:
            pass
        return out
