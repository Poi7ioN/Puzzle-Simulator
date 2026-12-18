"""Daily 5-Pair Puzzle Orchestrator using output/daily/<YYYY-MM-DD>/<33-engine-subfolders>/."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import random
from typing import Any, Callable

from config import CACHE_DIR, IST_TZ, NY_TZ, QUEUES_DIR
from engines.registry import (
    ENGINE_CATALOG,
    daily_date_dir,
    engine_daily_dir,
    ensure_daily_engine_dirs,
    get_engine_meta,
    list_engines,
)
from publisher.meta_client import MetaClient
from publisher.pair_runner import load_queue, save_queue, schedule_pair
from shared.compliance import assert_compliant_caption

# 5 daily ET windows (fit cleanly inside IG's <=22h container TTL when built 09:00-16:00 IST)
DEFAULT_PAIR_SLOTS_ET: tuple[tuple[int, int], ...] = (
    (8, 0),
    (11, 0),
    (14, 0),
    (17, 30),
    (21, 0),
)


def target_queue_date(now_ist: datetime | None = None) -> date:
    """Default studio date = today's IST calendar date."""
    return (now_ist or datetime.now(IST_TZ)).astimezone(IST_TZ).date()


def _get_engine_runner(engine_id: str) -> Callable[..., dict[str, Any]]:
    if engine_id == "01_rolling_curves_tusi_couple":
        from engines.rolling_curves import generate_and_render
        return generate_and_render
    raise NotImplementedError(f"Engine {engine_id!r} is registered in the 33-engine catalog but not implemented yet.")


def _slot_datetimes_et(date_str: str, slot_num: int) -> tuple[datetime, datetime]:
    d = date.fromisoformat(date_str)
    hh, mm = DEFAULT_PAIR_SLOTS_ET[(slot_num - 1) % len(DEFAULT_PAIR_SLOTS_ET)]
    reel_dt = datetime.combine(d, time(hh, mm), tzinfo=NY_TZ)
    img_dt = reel_dt + timedelta(minutes=1)
    return reel_dt, img_dt


def _make_pair_record(
    *,
    date_str: str,
    slot_num: int,
    engine_id: str,
    rendered: dict[str, Any],
) -> dict[str, Any]:
    reel_dt, img_dt = _slot_datetimes_et(date_str, slot_num)
    meta_info = get_engine_meta(engine_id)
    assert_compliant_caption(rendered["image_caption"])
    assert_compliant_caption(rendered["reel_caption"])

    return {
        "pair_id": f"{date_str}_pair_{slot_num:02d}",
        "slot_num": slot_num,
        "engine_id": engine_id,
        "engine_num": meta_info.num,
        "engine_title": meta_info.title,
        "archetype": meta_info.archetype,
        "seed": int(rendered["seed"]),
        "topology_fingerprint": rendered["topology_fingerprint"],
        "correct_key": rendered["correct_key"],
        "naive_trap_key": rendered["naive_trap_key"],
        "question_png": rendered["question_png"],
        "reel_mp4": rendered["reel_mp4"],
        "image_caption": rendered["image_caption"],
        "reel_caption": rendered["reel_caption"],
        "comment_prefix": "Watch the full physics simulation reveal here ->",
        "reel_publish_at_et": reel_dt.isoformat(),
        "image_publish_at_et": img_dt.isoformat(),
        "status": "RENDERED",
        "fb": {"status": "PENDING", "reel_post_id": "", "reel_video_id": "", "photo_post_id": "", "reel_permalink": "", "comment_id": ""},
        "ig": {"status": "PENDING", "reel_cid": "", "photo_cid": "", "reel_media_id": "", "photo_media_id": "", "reel_permalink": "", "comment_id": ""},
        "render_meta": rendered.get("meta", {}),
    }


def generate_single_engine(
    engine_id: str,
    *,
    date_str: str | None = None,
    slot_num: int = 1,
    seed: int | None = None,
    daily_root: Path | None = None,
    queues_dir: Path | None = None,
    cache_dir: Path = CACHE_DIR,
    fps: int = 60,
) -> dict[str, Any]:
    """Ensure all 33 child folders exist for `date_str`, render `engine_id`, and save queue entry."""
    d_str = date_str or target_queue_date().isoformat()
    ensure_daily_engine_dirs(d_str, daily_root=daily_root)
    runner = _get_engine_runner(engine_id)
    chosen_seed = int(seed) if seed is not None else random.randint(1, 99999)

    out_dir = engine_daily_dir(d_str, engine_id, daily_root=daily_root)
    rendered = runner(out_dir, seed=chosen_seed, file_prefix=f"pair_{slot_num:02d}", cache_dir=cache_dir, fps=fps)
    rec = _make_pair_record(date_str=d_str, slot_num=slot_num, engine_id=engine_id, rendered=rendered)

    qdata = load_queue(d_str, queues_dir)
    pairs = [p for p in qdata.get("pairs", []) if p.get("pair_id") != rec["pair_id"]]
    pairs.append(rec)
    pairs.sort(key=lambda x: int(x.get("slot_num", 99)))
    qdata["pairs"] = pairs
    qdata["daily_dir"] = str(daily_date_dir(d_str, daily_root))
    save_queue(qdata, queues_dir)
    return rec


def build_daily_batch(
    date_str: str | None = None,
    *,
    pair_count: int = 5,
    base_seed: int | None = None,
    daily_root: Path | None = None,
    queues_dir: Path | None = None,
    cache_dir: Path = CACHE_DIR,
    fps: int = 60,
) -> dict[str, Any]:
    """Create all 33 engine child folders under output/daily/<date>/ and build `pair_count` pairs."""
    d_str = date_str or target_queue_date().isoformat()
    ensure_daily_engine_dirs(d_str, daily_root=daily_root)

    existing = load_queue(d_str, queues_dir)
    existing_pairs = existing.get("pairs", [])
    locked = any(
        p.get("fb", {}).get("status") in ("SCHEDULED", "COMMENTED")
        or p.get("ig", {}).get("status") in ("CONTAINER_READY", "COMMENTED")
        for p in existing_pairs
    )
    if locked:
        return {"date_et": d_str, "locked": True, "pairs": existing_pairs}

    active_engines = list_engines(only_implemented=True)
    if not active_engines:
        raise RuntimeError("No implemented engines available to build.")

    seed_start = int(base_seed) if base_seed is not None else int(date.fromisoformat(d_str).strftime("%Y%m%d"))
    built_pairs: list[dict[str, Any]] = []
    for idx in range(1, max(1, int(pair_count)) + 1):
        eng = active_engines[(idx - 1) % len(active_engines)]
        rec = generate_single_engine(
            eng.engine_id,
            date_str=d_str,
            slot_num=idx,
            seed=seed_start + idx - 1,
            daily_root=daily_root,
            queues_dir=queues_dir,
            cache_dir=cache_dir,
            fps=fps,
        )
        built_pairs.append(rec)

    return {"date_et": d_str, "locked": False, "pairs": built_pairs}


def remake_pair(
    date_str: str,
    pair_id: str,
    *,
    override_engine_id: str | None = None,
    seed: int | None = None,
    daily_root: Path | None = None,
    queues_dir: Path | None = None,
    cache_dir: Path = CACHE_DIR,
    fps: int = 60,
) -> dict[str, Any]:
    qdata = load_queue(date_str, queues_dir)
    target = next((p for p in qdata.get("pairs", []) if p.get("pair_id") == pair_id), None)
    if not target:
        raise KeyError(f"Pair {pair_id!r} not found in queue {date_str}")
    eng_id = override_engine_id or str(target["engine_id"])
    slot_num = int(target.get("slot_num", 1))
    new_seed = int(seed) if seed is not None else int(target.get("seed", 0)) + 1
    return generate_single_engine(
        eng_id,
        date_str=date_str,
        slot_num=slot_num,
        seed=new_seed,
        daily_root=daily_root,
        queues_dir=queues_dir,
        cache_dir=cache_dir,
        fps=fps,
    )


def skip_pair(date_str: str, pair_id: str, *, queues_dir: Path | None = None) -> dict[str, Any]:
    qdata = load_queue(date_str, queues_dir)
    for p in qdata.get("pairs", []):
        if p.get("pair_id") == pair_id:
            p["status"] = "SKIPPED"
            save_queue(qdata, queues_dir)
            return p
    raise KeyError(f"Pair {pair_id!r} not found in queue {date_str}")


def schedule_daily_batch(
    date_str: str,
    *,
    queues_dir: Path | None = None,
    client: MetaClient | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Schedule all RENDERED active pairs on FB + stage IG containers cleanly."""
    meta = client or MetaClient()
    cur_utc = now_utc or datetime.now(timezone.utc)
    qdata = load_queue(date_str, queues_dir)
    pairs = qdata.get("pairs", [])
    scheduled_ids: list[str] = []
    skipped_ids: list[str] = []

    for idx, p in enumerate(pairs):
        if p.get("status") == "SKIPPED":
            skipped_ids.append(str(p.get("pair_id")))
            continue
        if p.get("fb", {}).get("status") in ("SCHEDULED", "COMMENTED"):
            continue

        reel_dt = datetime.fromisoformat(str(p["reel_publish_at_et"]))
        img_dt = datetime.fromisoformat(str(p["image_publish_at_et"]))
        # If testing near-term slots whose ET time already passed, push safely >= 15 min ahead
        if (reel_dt.astimezone(timezone.utc) - cur_utc).total_seconds() < 12 * 60:
            reel_dt = (cur_utc + timedelta(minutes=12 + idx * 2)).astimezone(NY_TZ)
            img_dt = reel_dt + timedelta(minutes=1)

        res = schedule_pair(
            pair_id=str(p["pair_id"]),
            engine_id=str(p["engine_id"]),
            question_png=Path(p["question_png"]),
            reel_mp4=Path(p["reel_mp4"]),
            reel_caption=str(p["reel_caption"]),
            image_caption=str(p["image_caption"]),
            comment_prefix=str(p.get("comment_prefix", "Watch the full physics simulation reveal here ->")),
            reel_publish_at=reel_dt,
            image_publish_at=img_dt,
            date_str=date_str,
            queues_dir=queues_dir,
            client=meta,
            now_utc=cur_utc,
        )
        # Preserve extra UI fields on the saved record
        q_latest = load_queue(date_str, queues_dir)
        for saved in q_latest.get("pairs", []):
            if saved.get("pair_id") == p.get("pair_id"):
                for k in ("slot_num", "engine_num", "engine_title", "archetype", "seed", "topology_fingerprint", "correct_key", "naive_trap_key", "image_caption", "reel_caption", "render_meta"):
                    if k in p:
                        saved[k] = p[k]
                saved["status"] = "SCHEDULED" if meta.publish_enabled else "DRY_RUN"
                break
        save_queue(q_latest, queues_dir)
        scheduled_ids.append(str(res["pair_id"]))

    return {"date_et": date_str, "publish_enabled": meta.publish_enabled, "scheduled": scheduled_ids, "skipped": skipped_ids}
