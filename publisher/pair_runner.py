"""Pure-stdlib Paired Publisher: Video Reel -> Question Image -> Comment #1 Link (FB + IG)."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

from config import NY_TZ, QUEUES_DIR
from publisher.meta_client import MetaApiError, MetaClient


def queue_path_for(date_str: str, queues_dir: Path | None = None) -> Path:
    return Path(queues_dir or QUEUES_DIR) / f"queue_{date_str}.json"


def load_queue(date_str: str, queues_dir: Path | None = None) -> dict[str, Any]:
    qp = queue_path_for(date_str, queues_dir)
    if not qp.exists():
        return {"date_et": date_str, "pairs": []}
    return json.loads(qp.read_text(encoding="utf-8"))


def save_queue(queue_data: dict[str, Any], queues_dir: Path | None = None) -> Path:
    d_str = str(queue_data["date_et"])
    qp = queue_path_for(d_str, queues_dir)
    qp.parent.mkdir(parents=True, exist_ok=True)
    qp.write_text(json.dumps(queue_data, indent=2), encoding="utf-8")
    return qp


def schedule_pair(
    *,
    pair_id: str,
    engine_id: str,
    question_png: Path | str,
    reel_mp4: Path | str,
    reel_caption: str,
    image_caption: str,
    comment_prefix: str = "Watch the full step-by-step physics simulation here ->",
    reel_publish_at: datetime,
    image_publish_at: datetime | None = None,
    date_str: str | None = None,
    queues_dir: Path | None = None,
    client: MetaClient | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Schedule FB Reel + FB Question Image and pre-stage IG Reel + IG Image containers."""
    meta = client or MetaClient()
    r_dt = reel_publish_at.astimezone(NY_TZ) if reel_publish_at.tzinfo else reel_publish_at.replace(tzinfo=NY_TZ)
    i_dt = image_publish_at or (r_dt + timedelta(minutes=1))
    i_dt = i_dt.astimezone(NY_TZ) if i_dt.tzinfo else i_dt.replace(tzinfo=NY_TZ)
    d_str = date_str or r_dt.date().isoformat()

    q_png = Path(question_png)
    r_mp4 = Path(reel_mp4)

    # 1. Facebook: Schedule Reel first, then Question Image 1 min later
    fb_reel = meta.publish_reel(
        r_mp4,
        reel_caption,
        scheduled_publish_time=r_dt,
        now_utc=now_utc,
    )
    fb_photo = meta.publish_photo(
        q_png,
        image_caption,
        scheduled_publish_time=i_dt,
        now_utc=now_utc,
    )

    # 2. Instagram: Pre-stage containers (IG Graph API has no native scheduled_publish_time)
    ig_reel_cid = ""
    ig_photo_cid = ""
    if meta.ig_business_id:
        ig_reel_res = meta.publish_ig_reel(r_mp4, reel_caption, publish_now=False)
        ig_photo_res = meta.publish_ig_photo(q_png, image_caption, publish_now=False)
        ig_reel_cid = str(ig_reel_res.get("creation_id", ""))
        ig_photo_cid = str(ig_photo_res.get("creation_id", ""))

    pair_entry: dict[str, Any] = {
        "pair_id": pair_id,
        "engine_id": engine_id,
        "question_png": str(q_png),
        "reel_mp4": str(r_mp4),
        "reel_publish_at_et": r_dt.isoformat(),
        "image_publish_at_et": i_dt.isoformat(),
        "comment_prefix": comment_prefix,
        "fb": {
            "reel_post_id": str(fb_reel.get("id", "")),
            "reel_video_id": str(fb_reel.get("video_id", "")),
            "photo_post_id": str(fb_photo.get("id", "")),
            "reel_permalink": "",
            "comment_id": "",
            "status": "SCHEDULED" if meta.publish_enabled else "DRY_RUN",
        },
        "ig": {
            "reel_cid": ig_reel_cid,
            "photo_cid": ig_photo_cid,
            "reel_media_id": "",
            "photo_media_id": "",
            "reel_permalink": "",
            "comment_id": "",
            "status": ("CONTAINER_READY" if meta.publish_enabled else "DRY_RUN") if meta.ig_business_id else "SKIPPED",
        },
    }

    qdata = load_queue(d_str, queues_dir)
    pairs = [p for p in qdata.get("pairs", []) if p.get("pair_id") != pair_id]
    pairs.append(pair_entry)
    qdata["pairs"] = pairs
    save_queue(qdata, queues_dir)
    return pair_entry


def run_due_pairs(
    *,
    date_str: str | None = None,
    bypass_gate: bool = False,
    now_utc: datetime | None = None,
    queues_dir: Path | None = None,
    client: MetaClient | None = None,
) -> dict[str, Any]:
    """Publish due IG containers (Reel -> Image -> Comment) and post FB Reel link onto FB Image."""
    meta = client or MetaClient()
    cur_utc = now_utc or datetime.now(timezone.utc)
    d_str = date_str or cur_utc.astimezone(NY_TZ).date().isoformat()
    qdata = load_queue(d_str, queues_dir)
    pairs = qdata.get("pairs", [])

    report: dict[str, Any] = {"date_et": d_str, "processed": [], "errors": []}

    for pair in pairs:
        pid = str(pair.get("pair_id", ""))
        prefix = str(pair.get("comment_prefix", "Watch the full physics simulation here ->")).strip()
        pub_at = datetime.fromisoformat(str(pair["image_publish_at_et"])).astimezone(timezone.utc)
        if not bypass_gate and cur_utc < pub_at:
            continue

        # --- Instagram: Publish Reel -> Fetch Permalink -> Publish Image -> Comment ---
        ig = pair.setdefault("ig", {})
        if meta.ig_business_id and ig.get("status") not in ("COMMENTED", "SKIPPED"):
            try:
                if not ig.get("reel_media_id") and ig.get("reel_cid"):
                    if meta.publish_enabled:
                        meta.wait_for_ig_container(ig["reel_cid"], max_attempts=6, sleep_sec=2.0)
                    r_pub = meta.publish_ig_container(ig["reel_cid"])
                    ig["reel_media_id"] = str(r_pub.get("id", ""))
                if ig.get("reel_media_id") and not ig.get("reel_permalink") and meta.publish_enabled:
                    ig["reel_permalink"] = meta.fetch_ig_permalink(ig["reel_media_id"], max_attempts=4, sleep_sec=1.5) or ""

                if not ig.get("photo_media_id") and ig.get("photo_cid"):
                    if meta.publish_enabled:
                        meta.wait_for_ig_container(ig["photo_cid"], max_attempts=6, sleep_sec=2.0)
                    p_pub = meta.publish_ig_container(ig["photo_cid"])
                    ig["photo_media_id"] = str(p_pub.get("id", ""))

                if ig.get("photo_media_id") and not ig.get("comment_id"):
                    link = ig.get("reel_permalink") or (
                        f"https://www.instagram.com/reel/{ig['reel_media_id']}/" if ig.get("reel_media_id") else ""
                    )
                    if link:
                        cmt = meta.post_ig_comment(ig["photo_media_id"], f"{prefix} {link}")
                        ig["comment_id"] = str(cmt.get("id", ""))
                        ig["status"] = "COMMENTED" if meta.publish_enabled else "DRY_RUN"
            except MetaApiError as exc:
                ig["status"] = "FAILED"
                ig["error"] = str(exc)
                report["errors"].append({"pair_id": pid, "platform": "ig", "error": str(exc)})

        # --- Facebook: Resolve Live Reel Permalink -> Comment #1 on FB Question Image ---
        fb = pair.setdefault("fb", {})
        if fb.get("status") not in ("COMMENTED",):
            try:
                vid = str(fb.get("reel_video_id") or fb.get("reel_post_id") or "")
                photo_pid = str(fb.get("photo_post_id") or "")
                if not fb.get("reel_permalink") and vid:
                    if meta.publish_enabled:
                        link = meta.fetch_video_permalink(vid, max_attempts=4, sleep_sec=1.5)
                        if not link and fb.get("reel_post_id") and fb["reel_post_id"] != vid:
                            link = meta.fetch_video_permalink(str(fb["reel_post_id"]), max_attempts=2, sleep_sec=1.0)
                        fb["reel_permalink"] = link or ""
                    else:
                        fb["reel_permalink"] = f"https://www.facebook.com/reel/{vid}/"

                if photo_pid and fb.get("reel_permalink") and not fb.get("comment_id"):
                    cmt = meta.post_comment(photo_pid, f"{prefix} {fb['reel_permalink']}")
                    fb["comment_id"] = str(cmt.get("id", ""))
                    fb["status"] = "COMMENTED" if meta.publish_enabled else "DRY_RUN"
            except MetaApiError as exc:
                fb["error"] = str(exc)
                report["errors"].append({"pair_id": pid, "platform": "fb", "error": str(exc)})

        report["processed"].append(pid)

    if pairs:
        save_queue(qdata, queues_dir)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Paired Reel->Image->Comment runner for Puzzle Simulator.")
    parser.add_argument("--run-due", action="store_true")
    parser.add_argument("--date", type=str, default=None)
    parser.add_argument("--bypass-gate", action="store_true")
    args = parser.parse_args(argv)

    if args.run_due:
        res = run_due_pairs(date_str=args.date, bypass_gate=args.bypass_gate)
        print(json.dumps(res, indent=2))
        return 1 if res.get("errors") else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
