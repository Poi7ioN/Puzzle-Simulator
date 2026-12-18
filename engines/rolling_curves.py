"""Sub-Engine #1: Rolling Curves (Hypocycloids: Tusi Couple R=2r, Deltoid R=3r, Astroid R=4r)."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import random

import numpy as np
from PIL import Image, ImageDraw

from config import CACHE_DIR
from core.audio import AudioTrack
from core.canvas import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_GOLD,
    ACCENT_GREEN,
    ACCENT_RED,
    TEXT_WHITE,
    add_glow_polyline,
    draw_blueprint_bg,
    draw_brand_watermark,
    draw_option_cards,
    draw_question_header,
    draw_status_pill,
    load_font,
    paste_supersampled_stage,
    render_pointer_hand,
)
from core.reel_builder import render_reel_mp4
from core.tts import synthesize_hook_tts


@dataclass(frozen=True)
class RollingCurvePuzzle:
    seed: int
    ratio: int  # R / r (2 = Tusi couple straight line, 3 = deltoid, 4 = 4-point star)
    topology_fingerprint: str
    question_line1: str
    question_line2: str
    tts_hook: str
    options: tuple[dict, ...]
    correct_key: str
    naive_trap_key: str
    verdict_text: str
    reel_caption: str
    image_caption: str


def hypocycloid_points(theta: np.ndarray, R: float = 1.0, r: float = 0.5) -> np.ndarray:
    """Return (N, 2) world coords (x right, y up) for wheel rolling CW from 12 o'clock."""
    cx = (R - r) * np.sin(theta)
    cy = (R - r) * np.cos(theta)
    spin = -((R - r) / r) * theta
    dx = r * np.sin(spin)
    dy = r * np.cos(spin)
    return np.column_stack([cx + dx, cy + dy])


def _chamfer_distance(a: np.ndarray, b: np.ndarray) -> float:
    d2 = np.sum((a[:, None, :] - b[None, :, :]) ** 2, axis=2)
    return float(0.5 * (np.sqrt(d2.min(axis=1)).mean() + np.sqrt(d2.min(axis=0)).mean()))


def build_rolling_curve_puzzle(seed: int = 0) -> RollingCurvePuzzle:
    """Generate and solver-verify a Rolling Curve puzzle (R/r in {2, 3, 4}) from `seed`."""
    rng = random.Random(int(seed))
    ratios = [2, 3, 4]
    ratio = ratios[int(seed) % len(ratios)]
    r_val = 1.0 / float(ratio)

    thetas = np.linspace(0.0, 2.0 * np.pi, 360, endpoint=False)
    true_pts = hypocycloid_points(thetas, R=1.0, r=r_val)

    # Candidate ground-truth shapes
    candidates = {
        "circle": np.column_stack([(1.0 - r_val) * np.sin(thetas), (1.0 - r_val) + (1.0 - r_val) * np.cos(thetas)]),
        "oval": np.column_stack([0.34 * np.sin(thetas), 1.0 * np.cos(thetas)]),
        "line": np.column_stack([np.zeros_like(thetas), np.cos(thetas)]),
        "deltoid": hypocycloid_points(thetas, R=1.0, r=1.0 / 3.0),
        "astroid": hypocycloid_points(thetas, R=1.0, r=0.25),
    }

    target_shape = {2: "line", 3: "deltoid", 4: "astroid"}[ratio]
    dists = {name: _chamfer_distance(true_pts, pts) for name, pts in candidates.items()}
    best_name = min(dists, key=dists.get)
    sorted_vals = sorted(dists.values())
    if best_name != target_shape or sorted_vals[1] < 0.08:
        raise RuntimeError(f"Uniqueness check failed for ratio={ratio}: {dists}")

    word_num = {2: "twice", 3: "three times", 4: "four times"}[ratio]
    meta_by_ratio = {
        2: {
            "correct": {"label": "STRAIGHT LINE", "shape": "line"},
            "naive": {"label": "CIRCLE", "shape": "circle"},
            "decoys": [
                {"label": "OVAL", "shape": "oval"},
                {"label": "3-POINT STAR", "shape": "deltoid"},
            ],
            "verdict_name": "TUSI COUPLE (STRAIGHT LINE)",
            "reel_cap": (
                "A wheel rolls without slipping inside a ring twice its size. "
                "Watch what path the red dot actually traces.\n\n"
                "Most intuition expects a smaller circle or oval—until the geometry locks into a Tusi couple.\n\n"
                "#physics #simulation #puzzle #geometry #kinematics"
            ),
            "img_cap": (
                "A wheel rolls inside a ring twice its size — what path does the red dot trace?\n\n"
                "Test your intuition first, then watch the full physics simulation proof.\n\n"
                "#physics #puzzle #brainteaser #geometry #simulation"
            ),
        },
        3: {
            "correct": {"label": "3-POINT CURVE", "shape": "deltoid"},
            "naive": {"label": "CIRCLE", "shape": "circle"},
            "decoys": [
                {"label": "STRAIGHT LINE", "shape": "line"},
                {"label": "4-POINT STAR", "shape": "astroid"},
            ],
            "verdict_name": "DELTOID (3-POINT HYPOCYCLOID)",
            "reel_cap": (
                "A wheel rolls inside a ring three times its size. "
                "Watch the sharp cusps trace out live.\n\n"
                "Because the inner wheel spins backward twice per orbit, it hits the outer wall at 3 crisp cusps.\n\n"
                "#physics #simulation #geometry #puzzle #kinematics"
            ),
            "img_cap": (
                "A wheel rolls inside a ring three times its size — what path does the red dot trace?\n\n"
                "Trace the motion in your head before watching the simulation.\n\n"
                "#physics #puzzle #brainteaser #geometry #simulation"
            ),
        },
        4: {
            "correct": {"label": "4-POINT STAR", "shape": "astroid"},
            "naive": {"label": "CIRCLE", "shape": "circle"},
            "decoys": [
                {"label": "OVAL", "shape": "oval"},
                {"label": "3-POINT CURVE", "shape": "deltoid"},
            ],
            "verdict_name": "ASTROID (4-POINT STAR)",
            "reel_cap": (
                "A wheel rolls inside a ring four times its size. "
                "Does the dot trace a circle, a line, or a 4-point star?\n\n"
                "Four clean contacts along the rim form a classic geometric astroid.\n\n"
                "#physics #simulation #geometry #puzzle #kinematics"
            ),
            "img_cap": (
                "A wheel rolls inside a ring four times its size — what path does the red dot trace?\n\n"
                "Check your spatial intuition before watching the simulation reveal.\n\n"
                "#physics #puzzle #brainteaser #geometry #simulation"
            ),
        },
    }[ratio]

    items = [meta_by_ratio["correct"], meta_by_ratio["naive"], *meta_by_ratio["decoys"]]
    rng.shuffle(items)
    keys = ["A", "B", "C", "D"]
    options = tuple({"key": k, **item} for k, item in zip(keys, items))
    correct_key = next(o["key"] for o in options if o["shape"] == meta_by_ratio["correct"]["shape"])
    naive_trap_key = next(o["key"] for o in options if o["shape"] == meta_by_ratio["naive"]["shape"])

    fp = hashlib.sha256(f"rolling_curves:ratio={ratio}".encode()).hexdigest()[:12]
    return RollingCurvePuzzle(
        seed=seed,
        ratio=ratio,
        topology_fingerprint=fp,
        question_line1=f"A wheel rolls inside a ring {word_num} its size.",
        question_line2="What path does the RED dot trace?",
        tts_hook=f"A wheel rolls inside a ring {word_num} its size. What path does the red dot trace?",
        options=options,
        correct_key=correct_key,
        naive_trap_key=naive_trap_key,
        verdict_text=f"ANSWER: {correct_key}  •  {meta_by_ratio['verdict_name']}",
        reel_caption=meta_by_ratio["reel_cap"],
        image_caption=meta_by_ratio["img_cap"],
    )


def build_tusi_couple_puzzle() -> RollingCurvePuzzle:
    """Backward-compatible helper returning the classic R = 2r Tusi Couple puzzle."""
    return build_rolling_curve_puzzle(seed=0)


def draw_shape_icon(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], shape: str, color: tuple[int, int, int]) -> None:
    x0, y0, x1, y1 = box
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    rad = min(x1 - x0, y1 - y0) * 0.42
    if shape == "circle":
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=color, width=5)
    elif shape == "oval":
        draw.ellipse([cx - rad * 0.58, cy - rad, cx + rad * 0.58, cy + rad], outline=color, width=5)
    elif shape == "line":
        draw.line([(cx, cy - rad), (cx, cy + rad)], fill=color, width=6)
        draw.ellipse([cx - 5, cy - rad - 5, cx + 5, cy - rad + 5], fill=color)
        draw.ellipse([cx - 5, cy + rad - 5, cx + 5, cy + rad + 5], fill=color)
    elif shape in ("triangle", "deltoid"):
        ts = np.linspace(0.0, 2.0 * np.pi, 90)
        pts_w = hypocycloid_points(ts, R=1.0, r=1.0 / 3.0)
        pts = [(cx + float(px) * rad, cy - float(py) * rad) for px, py in pts_w]
        draw.line(pts + [pts[0]], fill=color, width=5, joint="curve")
    elif shape == "astroid":
        ts = np.linspace(0.0, 2.0 * np.pi, 100)
        pts_w = hypocycloid_points(ts, R=1.0, r=0.25)
        pts = [(cx + float(px) * rad, cy - float(py) * rad) for px, py in pts_w]
        draw.line(pts + [pts[0]], fill=color, width=5, joint="curve")


def _draw_dashed_path(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], color: tuple[int, int, int, int], width: int = 5, stride: int = 2) -> None:
    for i in range(0, len(pts) - 1, stride * 2):
        seg_end = min(len(pts) - 1, i + stride)
        draw.line([pts[i], pts[seg_end]], fill=color, width=width)


def _draw_stage(
    hi: Image.Image,
    w: int,
    h: int,
    *,
    ratio: int = 2,
    theta: float,
    trail_thetas: np.ndarray | None = None,
    ghost_circle_progress: float = 0.0,
    ghost_mismatch: bool = False,
    show_all_ghost_choices: bool = False,
    dim_wrong_choices: float = 0.0,
    show_intro_arrow: bool = True,
    show_ratio_labels: bool = True,
    dot_pulse: float = 0.0,
) -> None:
    """Draw the outer toothed ring, rolling inner wheel, trails, and annotations at 2x scale."""
    d = ImageDraw.Draw(hi)
    cx = w * 0.5
    cy = h * 0.5
    R = min(w, h) * 0.38
    r_frac = 1.0 / float(ratio)
    r = R * r_frac

    def to_px(wx: float, wy: float) -> tuple[float, float]:
        return cx + wx * R, cy - wy * R

    d.line([(cx - R * 1.08, cy), (cx + R * 1.08, cy)], fill=(38, 60, 102, 130), width=3)
    d.line([(cx, cy - R * 1.08), (cx, cy + R * 1.08)], fill=(38, 60, 102, 130), width=3)

    ring_outer = R * 1.08
    d.ellipse([cx - ring_outer, cy - ring_outer, cx + ring_outer, cy + ring_outer], fill=(16, 28, 52, 220), outline=(72, 114, 178, 255), width=8)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(11, 19, 36, 235), outline=ACCENT_CYAN + (255,), width=7)

    n_outer_teeth = 24
    for i in range(n_outer_teeth):
        a = (2.0 * math.pi * i) / n_outer_teeth
        p_in = (cx + (R - 14) * math.sin(a), cy - (R - 14) * math.cos(a))
        p_out = (cx + (R + 2) * math.sin(a), cy - (R + 2) * math.cos(a))
        d.line([p_in, p_out], fill=(96, 165, 250, 210), width=6)

    naive_r = 1.0 - r_frac
    if show_all_ghost_choices:
        ts = np.linspace(0.0, 2.0 * math.pi, 120)
        alpha_wrong = int(round(125 * (1.0 - dim_wrong_choices)))
        if alpha_wrong > 8:
            c_pts = [to_px(naive_r * math.sin(t), naive_r + naive_r * math.cos(t)) for t in ts]
            _draw_dashed_path(d, c_pts, (*ACCENT_RED, alpha_wrong), width=4, stride=2)
            o_pts = [to_px(0.34 * math.sin(t), 1.0 * math.cos(t)) for t in ts]
            _draw_dashed_path(d, o_pts, (*ACCENT_AMBER, alpha_wrong), width=4, stride=2)

    if ghost_circle_progress > 0.0:
        n_g = max(2, int(round(120 * min(1.0, ghost_circle_progress))))
        ts_g = np.linspace(0.0, 2.0 * math.pi * min(1.0, ghost_circle_progress), n_g)
        g_pts = [to_px(naive_r * math.sin(t), naive_r + naive_r * math.cos(t)) for t in ts_g]
        g_col = ACCENT_RED if ghost_mismatch else ACCENT_GOLD
        _draw_dashed_path(d, g_pts, (*g_col, 235), width=8, stride=2)
        gx, gy = g_pts[-1]
        d.ellipse([gx - 18, gy - 18, gx + 18, gy + 18], fill=(*g_col, 210), outline=(255, 255, 255, 220), width=4)

    if trail_thetas is not None and len(trail_thetas) >= 2:
        pts_w = hypocycloid_points(trail_thetas, R=1.0, r=r_frac)
        pts_px = [to_px(float(wx), float(wy)) for wx, wy in pts_w]
        add_glow_polyline(hi, pts_px, ACCENT_GOLD, core_width=12, glow_width=34, blur_radius=12.0)

    wx_c = (1.0 - r_frac) * math.sin(theta)
    wy_c = (1.0 - r_frac) * math.cos(theta)
    wcx, wcy = to_px(wx_c, wy_c)
    spin = -((1.0 - r_frac) / r_frac) * theta

    d.ellipse([wcx - r, wcy - r, wcx + r, wcy + r], fill=(24, 48, 86, 195), outline=(203, 225, 255, 255), width=7)

    n_inner_teeth = max(8, n_outer_teeth // ratio)
    for i in range(n_inner_teeth):
        a = spin + (2.0 * math.pi * i) / n_inner_teeth
        p0 = (wcx + (r - 12) * math.sin(a), wcy - (r - 12) * math.cos(a))
        p1 = (wcx + (r + 4) * math.sin(a), wcy - (r + 4) * math.cos(a))
        d.line([p0, p1], fill=(226, 238, 255, 230), width=6)

    for k in range(4):
        a = spin + k * math.pi * 0.5
        sp = (wcx + (r - 16) * math.sin(a), wcy - (r - 16) * math.cos(a))
        col_spoke = ACCENT_GOLD + (230,) if k == 0 else (112, 150, 206, 190)
        d.line([(wcx, wcy), sp], fill=col_spoke, width=7 if k == 0 else 5)

    d.ellipse([wcx - 14, wcy - 14, wcx + 14, wcy + 14], fill=(226, 238, 255, 255), outline=(15, 23, 42, 255), width=4)

    dot_w = hypocycloid_points(np.array([theta]), R=1.0, r=r_frac)[0]
    dx, dy = to_px(float(dot_w[0]), float(dot_w[1]))

    if ghost_mismatch and ghost_circle_progress > 0.0:
        t_g = 2.0 * math.pi * min(1.0, ghost_circle_progress)
        gx, gy = to_px(naive_r * math.sin(t_g), naive_r + naive_r * math.cos(t_g))
        d.line([(dx, dy), (gx, gy)], fill=(*ACCENT_RED, 230), width=6)

    halo_r = 34 + 10 * math.sin(dot_pulse)
    d.ellipse([dx - halo_r, dy - halo_r, dx + halo_r, dy + halo_r], fill=(*ACCENT_RED, 75), outline=(*ACCENT_RED, 200), width=4)
    d.ellipse([dx - 21, dy - 21, dx + 21, dy + 21], fill=(*ACCENT_RED, 255), outline=(255, 255, 255, 255), width=5)

    f_lbl = load_font("bahnschrift.ttf", 44)
    f_sm = load_font("consolab.ttf", 42)
    if show_intro_arrow:
        arc_r = R * 1.18
        pts_arc = []
        for deg in range(18, 66, 3):
            a = math.radians(deg)
            pts_arc.append((cx + arc_r * math.sin(a), cy - arc_r * math.cos(a)))
        d.line(pts_arc, fill=(*ACCENT_GOLD, 240), width=9, joint="curve")
        ex, ey = pts_arc[-1]
        px, py = pts_arc[-2]
        ang = math.atan2(ey - py, ex - px)
        ah1 = (ex - 26 * math.cos(ang - 0.52), ey - 26 * math.sin(ang - 0.52))
        ah2 = (ex - 26 * math.cos(ang + 0.52), ey - 26 * math.sin(ang + 0.52))
        d.polygon([(ex + 6 * math.cos(ang), ey + 6 * math.sin(ang)), ah1, ah2], fill=(*ACCENT_GOLD, 255))

    if show_ratio_labels:
        if abs(theta) < 0.25 or abs(theta - 2.0 * math.pi) < 0.25:
            lx = cx - R * 0.92
            ly = cy - R * 1.21
            d.text((lx, ly), "RED DOT", font=f_lbl, fill=ACCENT_RED + (255,))
            d.line([(lx + 158, ly + 22), (dx - 26, dy - 10)], fill=ACCENT_RED + (240,), width=5)
        d.text((wcx + 22, wcy - 40), "r", font=f_lbl, fill=TEXT_WHITE + (240,))
        d.text((cx + R * 0.78, cy + R * 0.86), f"R = {ratio}r", font=f_sm, fill=ACCENT_CYAN + (245,))


def render_question_image(puzzle: RollingCurvePuzzle, out_png: Path) -> Path:
    """Render 1080x1350 (4:5) Question Image directly from Frame 0 geometry."""
    W, H = 1080, 1350
    canvas = draw_blueprint_bg(W, H)
    draw_brand_watermark(canvas, x=44, y=40, logo_size=40)
    bottom_hdr = draw_question_header(
        canvas,
        width=W,
        top_y=76,
        kicker=f"KINEMATIC PUZZLE  •  R = {puzzle.ratio}r",
        line1=puzzle.question_line1,
        line2=puzzle.question_line2,
        highlight_word="RED",
        highlight_color=(251, 113, 133),
        scale_factor=0.95,
    )

    stage_size = 620
    sx0 = (W - stage_size) // 2
    sy0 = bottom_hdr + 10
    paste_supersampled_stage(
        canvas,
        (sx0, sy0, sx0 + stage_size, sy0 + stage_size),
        lambda hi, hw, hh: _draw_stage(
            hi, hw, hh,
            ratio=puzzle.ratio,
            theta=0.0,
            show_intro_arrow=True,
            show_ratio_labels=True,
            dot_pulse=0.5,
        ),
    )

    draw_option_cards(
        canvas,
        cards=puzzle.options,
        box=(72, sy0 + stage_size + 16, W - 72, H - 48),
        draw_icon=draw_shape_icon,
    )
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png, format="PNG")
    return out_png


def _ease_in_out(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def render_solution_reel(
    puzzle: RollingCurvePuzzle,
    out_mp4: Path,
    *,
    cache_dir: Path = CACHE_DIR,
    fps: int = 60,
) -> tuple[Path, dict]:
    """Render 1080x1920 (9:16, 60 FPS) 4-act proof Reel with hook TTS, hand hint, wrong test & glow reveal."""
    W, H = 1080, 1920
    tts_samples, tts_dur = synthesize_hook_tts(puzzle.tts_hook, cache_dir=cache_dir, rate="+14%")

    t_hook_end = max(3.5, tts_dur + 0.50)
    t_wrong_dur = 4.0
    t_wrong_end = t_hook_end + t_wrong_dur
    t_rewind_dur = 0.50
    t_sim_start = t_wrong_end + t_rewind_dur
    t_sim_dur = 6.0
    t_sim_end = t_sim_start + t_sim_dur
    t_verdict_dur = 2.3
    total_dur = t_sim_end + t_verdict_dur

    audio = AudioTrack(total_dur)
    audio.add_stereo(0.08, tts_samples, gain=0.95)

    for frac in (0.28, 0.55, 0.80):
        audio.add_tick(t_hook_end * frac, freq=1350.0, dur=0.03, pan=0.0, gain=0.18)

    t_fail_stamp = t_hook_end + 2.65
    for k in range(5):
        audio.add_tick(t_hook_end + 0.45 + k * 0.42, freq=740.0 - k * 45.0, dur=0.035, pan=-0.2, gain=0.14)
    audio.add_error_buzz(t_fail_stamp, dur=0.36, gain=0.32)
    audio.add_whoosh(t_wrong_end + 0.04, dur=0.46, gain=0.28)

    def sim_theta(u: float) -> float:
        u = max(0.0, min(1.0, u))
        w = u - 0.05 * math.sin(2.0 * puzzle.ratio * math.pi * u)
        return 2.0 * math.pi * max(0.0, min(1.0, w))

    sample_u = np.linspace(0.0, 1.0, 600)
    sample_th = np.array([sim_theta(float(u)) for u in sample_u])
    for step_i in range(1, 25):
        target_rad = math.radians(step_i * 15.0)
        idx = int(np.searchsorted(sample_th, target_rad))
        if idx < len(sample_u):
            t_hit = t_sim_start + float(sample_u[idx]) * t_sim_dur
            speed_factor = abs(math.sin(target_rad))
            audio.add_tick(t_hit, freq=640.0 + 480.0 * speed_factor, dur=0.028, pan=0.25 * math.sin(target_rad), gain=0.20)

    # Cusp / milestone chimes evenly spaced around the orbit
    chimes = [587.33, 783.99, 880.00, 1046.50]
    for ci in range(1, puzzle.ratio + 1):
        target_rad = (2.0 * math.pi * ci) / float(puzzle.ratio)
        idx = min(len(sample_u) - 1, int(np.searchsorted(sample_th, target_rad)))
        t_chime = t_sim_start + float(sample_u[idx]) * t_sim_dur
        audio.add_chime(t_chime, freq=chimes[(ci - 1) % len(chimes)], dur=0.55, pan=0.0, gain=0.26)

    audio.add_chord(t_sim_end + 0.04, [523.25, 659.25, 783.99, 1046.50], dur=1.1, gain=0.24)
    wav_path = cache_dir / f"{out_mp4.stem}_audio.wav"
    audio.export_normalized_wav(wav_path)

    base_bg = draw_blueprint_bg(W, H)
    draw_brand_watermark(base_bg, x=48, y=64, logo_size=42)
    bottom_hdr = draw_question_header(
        base_bg,
        width=W,
        top_y=135,
        kicker=f"KINEMATIC PUZZLE  •  R = {puzzle.ratio}r",
        line1=puzzle.question_line1,
        line2=puzzle.question_line2,
        highlight_word="RED",
        highlight_color=(251, 113, 133),
        scale_factor=1.0,
    )

    stage_size = 820
    sx0 = (W - stage_size) // 2
    sy0 = bottom_hdr + 22
    stage_box = (sx0, sy0, sx0 + stage_size, sy0 + stage_size)
    cards_box = (60, sy0 + stage_size + 30, W - 96, sy0 + stage_size + 356)
    status_y = cards_box[3] + 28

    probe = base_bg.copy()
    card_centers = draw_option_cards(probe, cards=puzzle.options, box=cards_box, draw_icon=draw_shape_icon)
    naive_k = puzzle.naive_trap_key
    correct_k = puzzle.correct_key
    other_keys = [o["key"] for o in puzzle.options if o["key"] != naive_k]

    def render_frame(frame_idx: int, t: float) -> Image.Image:
        frame = base_bg.copy()
        states: dict[str, str] = {}
        theta = 0.0
        trail_thetas: np.ndarray | None = None
        ghost_prog = 0.0
        ghost_mismatch = False
        show_all_ghosts = False
        dim_wrongs = 0.0
        show_intro_arrow = False
        hand_pos: tuple[float, float] | None = None
        hand_tap = 0.0
        status_text = ""
        status_col = ACCENT_CYAN

        if t < t_hook_end:
            u = t / t_hook_end
            theta = 0.05 * math.sin(2.0 * math.pi * u * 1.5)
            show_intro_arrow = True
            status_text = "PICK YOUR ANSWER BEFORE IT ROLLS"
            status_col = ACCENT_CYAN

            p1 = card_centers[other_keys[0]]
            p2 = card_centers[other_keys[1]]
            pN = card_centers[naive_k]
            if u < 0.30:
                k = _ease_in_out(u / 0.30)
                hand_pos = (p1[0] + (p2[0] - p1[0]) * k, p1[1] + (p2[1] - p1[1]) * k + 18)
                states[other_keys[1] if k > 0.6 else other_keys[0]] = "hover"
            elif u < 0.65:
                k = _ease_in_out((u - 0.30) / 0.35)
                hand_pos = (p2[0] + (pN[0] - p2[0]) * k, p2[1] + (pN[1] - p2[1]) * k + 18)
                states[naive_k if k > 0.6 else other_keys[1]] = "hover"
            else:
                hand_pos = (pN[0], pN[1] + 18)
                states[naive_k] = "hover"
                hand_tap = max(0.0, min(1.0, (u - 0.72) / 0.22))

        elif t < t_wrong_end:
            if t < t_fail_stamp:
                u_run = (t - t_hook_end) / (t_fail_stamp - t_hook_end)
                theta = math.radians(125.0) * _ease_in_out(u_run)
                ghost_prog = 0.38 * _ease_in_out(u_run)
                ghost_mismatch = u_run > 0.35
                states[naive_k] = "testing"
                status_text = f"TESTING COMMON GUESS: {naive_k} (CIRCLE)"
                status_col = ACCENT_GOLD
            else:
                theta = math.radians(125.0)
                ghost_prog = 0.38
                ghost_mismatch = True
                states[naive_k] = "wrong"
                status_text = "NOT A CIRCLE  •  WATCH CLOSELY!"
                status_col = ACCENT_RED

        elif t < t_sim_start:
            u = (t - t_wrong_end) / t_rewind_dur
            theta = math.radians(125.0) * (1.0 - _ease_in_out(u))
            states[naive_k] = "wrong"
            status_text = "REWINDING  •  WATCH THE FULL ROLL"
            status_col = ACCENT_CYAN

        elif t < t_sim_end:
            u = (t - t_sim_start) / t_sim_dur
            theta = sim_theta(u)
            n_pts = max(2, int(round(2 + 240 * u)))
            trail_thetas = np.array([sim_theta(float(x)) for x in np.linspace(0.0, u, n_pts)])
            show_all_ghosts = True
            dim_wrongs = _ease_in_out(max(0.0, (u - 0.55) / 0.35))
            states[naive_k] = "wrong"
            status_text = "SIMULATING TRUE PATH..."
            status_col = ACCENT_CYAN

        else:
            theta = 2.0 * math.pi
            trail_thetas = np.linspace(0.0, 2.0 * math.pi, 240)
            show_all_ghosts = True
            dim_wrongs = 1.0
            states = {o["key"]: ("correct" if o["key"] == correct_k else "dim") for o in puzzle.options}
            status_text = puzzle.verdict_text
            status_col = ACCENT_GREEN

        paste_supersampled_stage(
            frame,
            stage_box,
            lambda hi, hw, hh: _draw_stage(
                hi, hw, hh,
                ratio=puzzle.ratio,
                theta=theta,
                trail_thetas=trail_thetas,
                ghost_circle_progress=ghost_prog,
                ghost_mismatch=ghost_mismatch,
                show_all_ghost_choices=show_all_ghosts,
                dim_wrong_choices=dim_wrongs,
                show_intro_arrow=show_intro_arrow,
                show_ratio_labels=True,
                dot_pulse=t * 5.0,
            ),
        )

        draw_option_cards(frame, cards=puzzle.options, box=cards_box, draw_icon=draw_shape_icon, states=states)
        draw_status_pill(frame, center_x=W * 0.5, y=status_y, text=status_text, accent=status_col, scale=1.0)

        if hand_pos is not None:
            render_pointer_hand(frame, hand_pos[0], hand_pos[1], scale=1.0, tap_progress=hand_tap)

        return frame

    render_reel_mp4(
        out_mp4,
        wav_path,
        width=W,
        height=H,
        fps=fps,
        duration_sec=total_dur,
        render_frame=render_frame,
    )
    meta = {
        "seed": puzzle.seed,
        "ratio": puzzle.ratio,
        "topology_fingerprint": puzzle.topology_fingerprint,
        "duration_sec": round(total_dur, 2),
        "tts_hook_sec": round(tts_dur, 2),
        "total_frames": int(round(total_dur * fps)),
        "fps": fps,
        "correct_key": puzzle.correct_key,
        "naive_trap_key": puzzle.naive_trap_key,
    }
    return out_mp4, meta


def generate_and_render(
    out_dir: Path,
    *,
    seed: int = 0,
    file_prefix: str = "puzzle",
    cache_dir: Path = CACHE_DIR,
    fps: int = 60,
) -> dict:
    """Standard Engine Interface used by daily_orchestrator & Studio."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    puzzle = build_rolling_curve_puzzle(seed=seed)

    q_png = out_dir / f"{file_prefix}_question.png"
    r_mp4 = out_dir / f"{file_prefix}_reel.mp4"
    img_cap_p = out_dir / "caption_image.txt"
    reel_cap_p = out_dir / "caption_reel.txt"

    render_question_image(puzzle, q_png)
    _, meta = render_solution_reel(puzzle, r_mp4, cache_dir=cache_dir, fps=fps)
    img_cap_p.write_text(puzzle.image_caption, encoding="utf-8")
    reel_cap_p.write_text(puzzle.reel_caption, encoding="utf-8")

    return {
        "engine_id": "01_rolling_curves_tusi_couple",
        "seed": puzzle.seed,
        "topology_fingerprint": puzzle.topology_fingerprint,
        "correct_key": puzzle.correct_key,
        "naive_trap_key": puzzle.naive_trap_key,
        "question_png": str(q_png),
        "reel_mp4": str(r_mp4),
        "image_caption_path": str(img_cap_p),
        "reel_caption_path": str(reel_cap_p),
        "image_caption": puzzle.image_caption,
        "reel_caption": puzzle.reel_caption,
        "meta": meta,
    }
