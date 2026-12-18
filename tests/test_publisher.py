"""Unit tests for Puzzle Simulator compliance, SQLite WAL state, MetaClient, token_helper & Telegram."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

import db
from publisher.ci_gate import build_reminder_status
from publisher.env_loader import load_local_env, write_env_updates
from publisher.meta_client import HttpResponse, MetaClient, validate_scheduled_time
from publisher.pair_runner import load_queue, run_due_pairs, schedule_pair
from publisher.telegram_client import TelegramClient
from publisher.token_helper import exchange_for_permanent_page_token, run_permission_test_calls
from shared.compliance import assert_compliant_caption, assert_compliant_comment


class ComplianceTests(unittest.TestCase):
    def test_caption_blocks_bait_and_external_urls(self) -> None:
        with self.assertRaises(ValueError):
            assert_compliant_caption("Comment your answer below!")
        with self.assertRaises(ValueError):
            assert_compliant_caption("Only geniuses can solve this!")
        with self.assertRaises(ValueError):
            assert_compliant_caption("Check https://example.com for the answer")
        ok = assert_compliant_caption("A wheel rolls inside a ring twice its size. Which path does the dot trace?")
        self.assertIn("wheel", ok)

    def test_comment_allows_native_meta_reel_links(self) -> None:
        msg = "Watch the simulation reveal here -> https://www.facebook.com/reel/123456789/"
        self.assertEqual(assert_compliant_comment(msg), msg)
        with self.assertRaises(ValueError):
            assert_compliant_comment("Join https://t.me/spamgroup now")


class DbTests(unittest.TestCase):
    def test_post_lifecycle_and_60_day_fingerprint_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            db.init_db(db_path)
            p1 = db.create_or_get_post(
                slot="slot_1",
                engine_id="rolling_curves",
                sub_idea="tusi_couple",
                seed=42,
                topology_fingerprint="rc_tusi_r2",
                correct_key="C",
                idempotency_key="2026-12-18_slot_1",
                spec={"ratio": 2},
                db_path=db_path,
            )
            p2 = db.create_or_get_post(
                slot="slot_1",
                engine_id="rolling_curves",
                sub_idea="tusi_couple",
                seed=99,
                topology_fingerprint="rc_tusi_r2",
                correct_key="C",
                idempotency_key="2026-12-18_slot_1",
                spec={"ratio": 2},
                db_path=db_path,
            )
            self.assertEqual(p1["id"], p2["id"])
            self.assertTrue(db.has_recent_fingerprint("rc_tusi_r2", days=60, db_path=db_path))
            db.update_post_state(p1["id"], "published", fb_photo_id="111", fb_reel_id="222", db_path=db_path)
            self.assertFalse(db.has_recent_fingerprint("unseen_fp", days=60, db_path=db_path))


class MetaAndTokenTests(unittest.TestCase):
    def test_schedule_bounds(self) -> None:
        now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            validate_scheduled_time(now + timedelta(minutes=5), now_utc=now)
        with self.assertRaises(ValueError):
            validate_scheduled_time(now + timedelta(days=35), now_utc=now, is_reel=True)
        ts = validate_scheduled_time(now + timedelta(hours=2), now_utc=now, is_reel=True)
        self.assertGreater(ts, int(now.timestamp()))

    def test_fb_reel_photo_comment_and_ig_mock_calls(self) -> None:
        calls: list[tuple[str, str]] = []

        def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> HttpResponse:
            calls.append((method, url))
            if "/oauth/access_token" in url:
                return HttpResponse(200, json.dumps({"access_token": "long_user_tok"}).encode())
            if "/999888?" in url:
                return HttpResponse(200, json.dumps({
                    "id": "999888",
                    "name": "Puzzle Simulator",
                    "access_token": "perm_page_tok",
                    "instagram_business_account": {"id": "777666", "username": "puzzlesimulator"},
                }).encode())
            if "/me?" in url:
                return HttpResponse(200, json.dumps({"id": "999888", "name": "Puzzle Simulator"}).encode())
            if "/999888/feed" in url and method == "GET":
                return HttpResponse(200, json.dumps({"data": []}).encode())
            if "/999888/feed" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "999888_123"}).encode())
            if "/999888_123/comments" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "cmt_1"}).encode())
            if "/999888_123/comments" in url and method == "GET":
                return HttpResponse(200, json.dumps({"data": [{"id": "cmt_1"}]}).encode())
            if "/777666?" in url:
                return HttpResponse(200, json.dumps({"id": "777666", "username": "puzzlesimulator"}).encode())
            if "/777666/media?" in url and method == "GET":
                return HttpResponse(200, json.dumps({"data": []}).encode())
            if "api.imgbb.com/1/upload" in url:
                return HttpResponse(200, json.dumps({"data": {"url": "https://i.ibb.co/test/img.jpg"}}).encode())
            if "/777666/media?" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "cid_1"}).encode())
            if "/cid_1?" in url:
                return HttpResponse(200, json.dumps({"id": "cid_1", "status_code": "FINISHED"}).encode())
            if "/777666/media_publish" in url:
                return HttpResponse(200, json.dumps({"id": "ig_media_1"}).encode())
            if "/ig_media_1/comments" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "ig_cmt_1"}).encode())
            if "/ig_media_1/comments" in url and method == "GET":
                return HttpResponse(200, json.dumps({"data": [{"id": "ig_cmt_1"}]}).encode())
            if "/999888/video_reels" in url:
                if body and b"upload_phase=start" in body:
                    return HttpResponse(200, json.dumps({"video_id": "vid_55", "upload_url": "https://rupload.facebook.com/video-upload/v21.0/vid_55"}).encode())
                return HttpResponse(200, json.dumps({"success": True, "post_id": "999888_vid55"}).encode())
            if "rupload.facebook.com" in url:
                return HttpResponse(200, json.dumps({"success": True}).encode())
            if "/vid_55?" in url:
                return HttpResponse(200, json.dumps({"permalink_url": "/reel/vid_55/"}).encode())
            return HttpResponse(200, json.dumps({"success": True}).encode())

        ex = exchange_for_permanent_page_token(
            app_id="app1",
            app_secret="sec1",
            short_user_token="short1",
            target_page_id="999888",
            transport=transport,
        )
        self.assertEqual(ex["META_PAGE_TOKEN"], "perm_page_tok")
        self.assertEqual(ex["IG_BUSINESS_ID"], "777666")

        rep = run_permission_test_calls(
            ex["META_PAGE_ID"],
            ex["META_PAGE_TOKEN"],
            ex["IG_BUSINESS_ID"],
            imgbb_api_key="ibb_key",
            transport=transport,
        )
        self.assertTrue(rep["me"]["ok"])
        self.assertTrue(rep["draft_deleted"])
        self.assertTrue(rep["ig_test_deleted"])

        with tempfile.TemporaryDirectory() as td:
            mp4 = Path(td) / "demo.mp4"
            mp4.write_bytes(b"fake_mp4")
            client = MetaClient("999888", "perm_page_tok", "777666", publish_enabled=True, transport=transport)
            reel = client.publish_reel(mp4, "Test physics reel.", poll_permalink=True)
            self.assertEqual(reel["video_id"], "vid_55")
            self.assertEqual(reel["permalink_url"], "https://www.facebook.com/reel/vid_55/")

    def test_ig_staging_falls_back_to_temp_fb_photo_when_imgbb_fails(self) -> None:
        deleted_ids: list[str] = []

        def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> HttpResponse:
            if "api.imgbb.com" in url:
                return HttpResponse(503, json.dumps({"error": {"message": "Imgbb down"}}).encode())
            if "/999888/photos" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "tmp_fb_photo_1"}).encode())
            if "/tmp_fb_photo_1?" in url and method == "GET":
                return HttpResponse(200, json.dumps({"images": [{"source": "https://scontent.fbcdn.net/test.jpg"}]}).encode())
            if "/777666/media?" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "cid_fallback"}).encode())
            if "/cid_fallback?" in url:
                return HttpResponse(200, json.dumps({"id": "cid_fallback", "status_code": "FINISHED"}).encode())
            if "/tmp_fb_photo_1?" in url and method == "DELETE":
                deleted_ids.append("tmp_fb_photo_1")
                return HttpResponse(200, json.dumps({"success": True}).encode())
            return HttpResponse(200, json.dumps({"success": True}).encode())

        with tempfile.TemporaryDirectory() as td:
            img = Path(td) / "q.jpg"
            img.write_bytes(b"fake_jpg")
            client = MetaClient("999888", "tok", "777666", imgbb_api_key="bad_key", publish_enabled=True, transport=transport)
            cid = client.create_ig_image_container(img, "Deterministic puzzle test.")
            self.assertEqual(cid, "cid_fallback")
            self.assertEqual(deleted_ids, ["tmp_fb_photo_1"])


class TelegramAndReminderTests(unittest.TestCase):
    def test_telegram_prefix_and_reminder(self) -> None:
        sent: list[dict] = []

        def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> HttpResponse:
            sent.append(json.loads(body.decode("utf-8")))
            return HttpResponse(200, json.dumps({"ok": True, "result": {"message_id": 1}}).encode())

        tg = TelegramClient(bot_token="bot123", chat_id="999", transport=transport)
        tg.send_message("Hello world")
        self.assertTrue(sent[0]["text"].startswith("[Puzzle Simulator] Hello world"))

        with tempfile.TemporaryDirectory() as td:
            st = build_reminder_status("2026-12-19", queues_dir=Path(td))
            self.assertTrue(st["needs_reminder"])

    def test_schedule_pair_and_run_due_pairs_fb_and_ig(self) -> None:
        now = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)
        reel_dt = now + timedelta(minutes=20)
        img_dt = now + timedelta(minutes=21)
        posted_comments: list[str] = []

        def transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> HttpResponse:
            if "/feed" in url or "/scheduled_posts" in url:
                return HttpResponse(200, json.dumps({"data": []}).encode())
            if "/video_reels" in url:
                if body and b"upload_phase=start" in body:
                    return HttpResponse(200, json.dumps({"video_id": "fb_vid_9", "upload_url": "https://rupload.facebook.com/video-upload/v21.0/fb_vid_9"}).encode())
                return HttpResponse(200, json.dumps({"success": True, "post_id": "999_fb_vid_9"}).encode())
            if "rupload.facebook.com" in url:
                return HttpResponse(200, json.dumps({"success": True}).encode())
            if "/999888/photos" in url and method == "POST":
                return HttpResponse(200, json.dumps({"id": "fb_photo_9", "post_id": "999_fb_photo_9"}).encode())
            if "api.imgbb.com" in url:
                return HttpResponse(200, json.dumps({"data": {"url": "https://i.ibb.co/test/q.jpg"}}).encode())
            if "/777666/media?" in url and method == "POST":
                if body and b"REELS" in body:
                    return HttpResponse(200, json.dumps({"id": "ig_reel_cid"}).encode())
                return HttpResponse(200, json.dumps({"id": "ig_photo_cid"}).encode())
            if "/ig_reel_cid?" in url or "/ig_photo_cid?" in url:
                return HttpResponse(200, json.dumps({"status_code": "FINISHED"}).encode())
            if "/777666/media_publish" in url:
                if body and b"ig_reel_cid" in body:
                    return HttpResponse(200, json.dumps({"id": "ig_reel_media_9"}).encode())
                return HttpResponse(200, json.dumps({"id": "ig_photo_media_9"}).encode())
            if "/ig_reel_media_9?" in url:
                return HttpResponse(200, json.dumps({"permalink": "https://www.instagram.com/reel/IG9/"}).encode())
            if "/fb_vid_9?" in url:
                return HttpResponse(200, json.dumps({"permalink_url": "/reel/FB9/"}).encode())
            if "/comments" in url and method == "POST":
                posted_comments.append(url)
                return HttpResponse(200, json.dumps({"id": f"cmt_{len(posted_comments)}"}).encode())
            return HttpResponse(200, json.dumps({"success": True}).encode())

        with tempfile.TemporaryDirectory() as td:
            qdir = Path(td) / "queues"
            png = Path(td) / "q.png"
            mp4 = Path(td) / "r.mp4"
            png.write_bytes(b"png")
            mp4.write_bytes(b"mp4")

            client = MetaClient("999888", "tok", "777666", imgbb_api_key="ibb", publish_enabled=True, transport=transport)
            pair = schedule_pair(
                pair_id="2026-12-18_demo_01",
                engine_id="rolling_curves",
                question_png=png,
                reel_mp4=mp4,
                reel_caption="Watch the Tusi couple proof.",
                image_caption="Which path does the red dot trace?",
                reel_publish_at=reel_dt,
                image_publish_at=img_dt,
                date_str="2026-12-18",
                queues_dir=qdir,
                client=client,
                now_utc=now,
            )
            self.assertEqual(pair["fb"]["status"], "SCHEDULED")
            self.assertEqual(pair["ig"]["status"], "CONTAINER_READY")

            # Before publish time -> skipped
            early = run_due_pairs(date_str="2026-12-18", now_utc=now + timedelta(minutes=5), queues_dir=qdir, client=client)
            self.assertEqual(early["processed"], [])

            # After publish time -> publishes IG Reel -> IG Photo -> IG Comment + FB Comment
            due = run_due_pairs(date_str="2026-12-18", now_utc=img_dt + timedelta(minutes=1), queues_dir=qdir, client=client)
            self.assertEqual(due["errors"], [])
            self.assertEqual(due["processed"], ["2026-12-18_demo_01"])
            saved = load_queue("2026-12-18", qdir)["pairs"][0]
            self.assertEqual(saved["fb"]["status"], "COMMENTED")
            self.assertEqual(saved["ig"]["status"], "COMMENTED")
            self.assertEqual(saved["fb"]["reel_permalink"], "https://www.facebook.com/reel/FB9/")
            self.assertEqual(saved["ig"]["reel_permalink"], "https://www.instagram.com/reel/IG9/")


if __name__ == "__main__":
    unittest.main()
