"""Sub-Engine #1: Rolling Curves (Hypocycloid / Tusi Couple R = 2r, Deltoid R = 3r, Astroid R = 4r)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from core.audio import AudioTrack
from core.canvas import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_GOLD,
    ACCENT_GREEN,
    ACCENT_RED,
    BG_NAVY,
    BORDER_SUBTLE,
    TEXT_MUTED,
    TEXT_WHITE,
    add_glow_polyline,
    draw_blueprint_bg,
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
    ratio: int  # R / r (2 = Tusi couple straight line, 3 = deltoid, 4 = astroid)
    question_line1: str
    question_line2: str
    tts_hook: str
    options: tuple[dict, ...]
    correct_key: str
    naive_trap_key: str
    verdict_text: str


def build_tusi_couple_puzzle() -> RollingCurvePuzzle:
    """Construct and solver-verify the classic R = 2r Tusi Couple rolling puzzle."""
    # Solver verification: sample true hypocycloid vs candidate shapes using symmetric Chamfer distance
    thetas = np.linspace(0.0, 2.0 * np.pi, 360, endpoint=False)
    true_pts = hypocycloid_points(thetas, R=1.0, r=0.5)

    # Candidate 1: Circle of radius 0.5 centered at (0, 0.5)
    circle_pts = np.column_stack([0.5 * np.sin(thetas), 0.5 + 0.5 * np.cos(thetas)])
    # Candidate 2: Oval (x radius 0.32, y radius 1.0)
    oval_pts = np.column_stack([0.32 * np.sin(thetas), 1.0 * np.cos(thetas)])
    # Candidate 3: Vertical straight line y in [-1, 1]
    line_pts = np.column_stack([np.zeros_like(thetas), np.cos(thetas)])
    # Candidate 4: Rounded triangle / deltoid
    tri_pts = hypocycloid_points(thetas, R=1.0, r=1.0 / 3.0)

    dists = {
        "circle": _chamfer_distance(true_pts, circle_pts),
        "oval": _chamfer_distance(true_pts, oval_pts),
        "line": _chamfer_distance(true_pts, line_pts),
        "triangle": _chamfer_distance(true_pts, tri_pts),
    }
    best_shape = min(dists, key=dists.get)
    sorted_vals = sorted(dists.values())
    if best_shape != "line" or sorted_vals[1] < 0.08:
        raise RuntimeError(f"Uniqueness check failed: {dists}")

    options = (
        {"key": "A", "label": "CIRCLE", "shape": "circle"},
        {"key": "B", "label": "OVAL", "shape": "oval"},
        {"key": "C", "label": "STRAIGHT LINE", "shape": "line"},
        {"key": "D", "label": "TRIANGLE", "shape": "triangle"},
    )
    return RollingCurvePuzzle(
        ratio=2,
        question_line1="A wheel rolls inside a ring twice its size.",
        question_line2="What path does the RED dot trace?",
        tts_hook="A wheel rolls inside a ring twice its size. What path does the red dot trace?",
        options=options,
        correct_key="C",
        naive_trap_key="A",
        verdict_text="ANSWER: C  •  TUSI COUPLE (STRAIGHT LINE)",
    )


def hypocycloid_points(theta: np.ndarray, R: float = 1.0, r: float = 0.5) -> np.ndarray:
    """Return (N, 2) world coords (x right, y up) for wheel rolling CW from 12 o'clock."""
    # Center of inner wheel at angle theta CW from +Y:
    cx = (R - r) * np.sin(theta)
    cy = (R - r) * np.cos(theta)
    # No-slip spin relative to world +Y (for R=2r, phi = -theta):
    spin = -((R - r) / r) * theta
    dx = r * np.sin(spin)
    dy = r * np.cos(spin)
    return np.column_stack([cx + dx, cy + dy])


def _chamfer_distance(a: np.ndarray, b: np.ndarray) -> float:
    d2 = np.sum((a[:, None, :] - b[None, :, :]) ** 2, axis=2)
    return float(0.5 * (np.sqrt(d2.min(axis=1)).mean() + np.sqrt(d2.min(axis=0)).mean()))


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
    elif shape == "triangle":
        pts = [
            (cx, cy - rad),
            (cx + rad * 0.9, cy + rad * 0.78),
            (cx - rad * 0.9, cy + rad * 0.78),
        ]
        draw.polygon(pts, outline=color)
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
    r = R * 0.5

    def to_px(wx: float, wy: float) -> tuple[float, float]:
        return cx + wx * R, cy - wy * R

    # Faint calibration crosshairs inside ring
    d.line([(cx - R * 1.08, cy), (cx + R * 1.08, cy)], fill=(38, 60, 102, 130), width=3)
    d.line([(cx, cy - R * 1.08), (cx, cy + R * 1.08)], fill=(38, 60, 102, 130), width=3)

    # Outer stationary ring (ring body + internal gear notches)
    ring_outer = R * 1.08
    d.ellipse([cx - ring_outer, cy - ring_outer, cx + ring_outer, cy + ring_outer], fill=(16, 28, 52, 220), outline=(72, 114, 178, 255), width=8)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(11, 19, 36, 235), outline=ACCENT_CYAN + (255,), width=7)

    # 24 internal tooth notches along outer ring
    n_outer_teeth = 24
    for i in range(n_outer_teeth):
        a = (2.0 * math.pi * i) / n_outer_teeth
        p_in = (cx + (R - 14) * math.sin(a), cy - (R - 14) * math.cos(a))
        p_out = (cx + (R + 2) * math.sin(a), cy - (R + 2) * math.cos(a))
        d.line([p_in, p_out], fill=(96, 165, 250, 210), width=6)

    # Optional faint candidate ghost shapes during Act 3 progressive reveal
    if show_all_ghost_choices:
        ts = np.linspace(0.0, 2.0 * math.pi, 120)
        alpha_wrong = int(round(125 * (1.0 - dim_wrong_choices)))
        if alpha_wrong > 8:
            c_pts = [to_px(0.5 * math.sin(t), 0.5 + 0.5 * math.cos(t)) for t in ts]
            _draw_dashed_path(d, c_pts, (*ACCENT_RED, alpha_wrong), width=4, stride=2)
            o_pts = [to_px(0.32 * math.sin(t), 1.0 * math.cos(t)) for t in ts]
            _draw_dashed_path(d, o_pts, (*ACCENT_AMBER, alpha_wrong), width=4, stride=2)

    # Act 2 Naive Circle Ghost Path
    if ghost_circle_progress > 0.0:
        n_g = max(2, int(round(120 * min(1.0, ghost_circle_progress))))
        ts_g = np.linspace(0.0, 2.0 * math.pi * min(1.0, ghost_circle_progress), n_g)
        g_pts = [to_px(0.5 * math.sin(t), 0.5 + 0.5 * math.cos(t)) for t in ts_g]
        g_col = ACCENT_RED if ghost_mismatch else ACCENT_GOLD
        _draw_dashed_path(d, g_pts, (*g_col, 235), width=8, stride=2)
        # Ghost expected dot along circle
        gx, gy = g_pts[-1]
        d.ellipse([gx - 18, gy - 18, gx + 18, gy + 18], fill=(*g_col, 210), outline=(255, 255, 255, 220), width=4)

    # Glowing true trail drawn behind dot
    if trail_thetas is not None and len(trail_thetas) >= 2:
        pts_w = hypocycloid_points(trail_thetas, R=1.0, r=0.5)
        pts_px = [to_px(float(wx), float(wy)) for wx, wy in pts_w]
        add_glow_polyline(hi, pts_px, ACCENT_GOLD, core_width=12, glow_width=34, blur_radius=12.0)

    # Inner rolling wheel geometry
    wx_c = (1.0 - 0.5) * math.sin(theta)
    wy_c = (1.0 - 0.5) * math.cos(theta)
    wcx, wcy = to_px(wx_c, wy_c)
    spin = -theta  # world orientation of wheel (rad CW from +Y)

    # Wheel disc + semi-transparent fill so trail underneath remains legible
    d.ellipse([wcx - r, wcy - r, wcx + r, wcy + r], fill=(24, 48, 86, 195), outline=(203, 225, 255, 255), width=7)

    # 12 meshing teeth around inner wheel
    n_inner_teeth = 12
    for i in range(n_inner_teeth):
        a = spin + (2.0 * math.pi * i) / n_inner_teeth
        p0 = (wcx + (r - 12) * math.sin(a), wcy - (r - 12) * math.cos(a))
        p1 = (wcx + (r + 4) * math.sin(a), wcy - (r + 4) * math.cos(a))
        d.line([p0, p1], fill=(226, 238, 255, 230), width=6)

    # 4 inner spokes so rotation is visually unmistakable
    for k in range(4):
        a = spin + k * math.pi * 0.5
        sp = (wcx + (r - 18) * math.sin(a), wcy - (r - 18) * math.cos(a))
        col_spoke = ACCENT_GOLD + (230,) if k == 0 else (112, 150, 206, 190)
        d.line([(wcx, wcy), sp], fill=col_spoke, width=7 if k == 0 else 5)

    # Inner hub
    d.ellipse([wcx - 16, wcy - 16, wcx + 16, wcy + 16], fill=(226, 238, 255, 255), outline=(15, 23, 42, 255), width=4)

    # Target RED dot on rim (at spoke k == 0, spin angle)
    dot_w = hypocycloid_points(np.array([theta]), R=1.0, r=0.5)[0]
    dx, dy = to_px(float(dot_w[0]), float(dot_w[1]))

    # If ghost mismatch (Act 2), draw red separation tether between actual dot & expected circle dot
    if ghost_mismatch and ghost_circle_progress > 0.0:
        t_g = 2.0 * math.pi * min(1.0, ghost_circle_progress)
        gx, gy = to_px(0.5 * math.sin(t_g), 0.5 + 0.5 * math.cos(t_g))
        d.line([(dx, dy), (gx, gy)], fill=(*ACCENT_RED, 230), width=6)

    halo_r = 34 + 10 * math.sin(dot_pulse)
    d.ellipse([dx - halo_r, dy - halo_r, dx + halo_r, dy + halo_r], fill=(*ACCENT_RED, 75), outline=(*ACCENT_RED, 200), width=4)
    d.ellipse([dx - 21, dy - 21, dx + 21, dy + 21], fill=(*ACCENT_RED, 255), outline=(255, 255, 255, 255), width=5)

    # Optional intro rotation cue arrow + R / r labels (on static Question Image & Act 1)
    f_lbl = load_font("bahnschrift.ttf", 44)
    f_sm = load_font("consolab.ttf", 42)
    if show_intro_arrow:
        # Curved clockwise arrow outside upper-right of outer ring
        arc_r = R * 1.18
        pts_arc = []
        for deg in range(18, 66, 3):
            a = math.radians(deg)
            pts_arc.append((cx + arc_r * math.sin(a), cy - arc_r * math.cos(a)))
        d.line(pts_arc, fill=(*ACCENT_GOLD, 240), width=9, joint="curve")
        # Arrowhead at end
        ex, ey = pts_arc[-1]
        px, py = pts_arc[-2]
        ang = math.atan2(ey - py, ex - px)
        ah1 = (ex - 26 * math.cos(ang - 0.52), ey - 26 * math.sin(ang - 0.52))
        ah2 = (ex - 26 * math.cos(ang + 0.52), ey - 26 * math.sin(ang + 0.52))
        d.polygon([(ex + 6 * math.cos(ang), ey + 6 * math.sin(ang)), ah1, ah2], fill=(*ACCENT_GOLD, 255))

    if show_ratio_labels:
        # Place "RED DOT" cleanly outside upper-left of ring when near 12 o'clock (never overlaps ring)
        if abs(theta) < 0.25 or abs(theta - 2.0 * math.pi) < 0.25:
            lx = cx - R * 0.92
            ly = cy - R * 1.21
            d.text((lx, ly), "RED DOT", font=f_lbl, fill=ACCENT_RED + (255,))
            d.line([(lx + 158, ly + 22), (dx - 26, dy - 10)], fill=ACCENT_RED + (240,), width=5)
        # Clean "r" inside wheel and "R = 2r" outside bottom-right of ring
        d.text((wcx + 26, wcy - 44), "r", font=f_lbl, fill=TEXT_WHITE + (240,))
        d.text((cx + R * 0.78, cy + R * 0.86), "R = 2r", font=f_sm, fill=ACCENT_CYAN + (245,))


def render_question_image(puzzle: RollingCurvePuzzle, out_png: Path) -> Path:
    """Render 1080x1350 (4:5) Question Image directly from Frame 0 geometry."""
    W, H = 1080, 1350
    canvas = draw_blueprint_bg(W, H)
    bottom_hdr = draw_question_header(
        canvas,
        width=W,
        top_y=52,
        kicker="KINEMATIC PUZZLE  •  #01",
        line1=puzzle.question_line1,
        line2=puzzle.question_line2,
        highlight_word="RED",
        highlight_color=(251, 113, 133),
        scale_factor=0.96,
    )

    stage_size = 640
    sx0 = (W - stage_size) // 2
    sy0 = bottom_hdr + 12
    paste_supersampled_stage(
        canvas,
        (sx0, sy0, sx0 + stage_size, sy0 + stage_size),
        lambda hi, hw, hh: _draw_stage(
            hi, hw, hh,
            theta=0.0,
            show_intro_arrow=True,
            show_ratio_labels=True,
            dot_pulse=0.5,
        ),
    )

    draw_option_cards(
        canvas,
        cards=puzzle.options,
        box=(72, sy0 + stage_size + 18, W - 72, H - 56),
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
    cache_dir: Path,
    fps: int = 60,
) -> tuple[Path, dict]:
    """Render 1080x1920 (9:16, 60 FPS) 4-act proof Reel with hook TTS, hand hint, wrong test & glow reveal."""
    W, H = 1080, 1920

    # 1. Generate Hook-Only Neural TTS first so Act 1 timing adapts cleanly to spoken length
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

    # 2. Build Event-Locked Procedural Audio Track
    audio = AudioTrack(total_dur)
    audio.add_stereo(0.08, tts_samples, gain=0.95)

    # Subtle UI ticks as Hand Pointer hovers options in Act 1
    for frac in (0.28, 0.55, 0.80):
        audio.add_tick(t_hook_end * frac, freq=1350.0, dur=0.03, pan=0.0, gain=0.18)

    # Act 2 wrong-guess audio (gentle clicks as ghost circle splits from dot -> error buzz -> rewind whoosh)
    t_fail_stamp = t_hook_end + 2.65
    for k in range(5):
        audio.add_tick(t_hook_end + 0.45 + k * 0.42, freq=740.0 - k * 45.0, dur=0.035, pan=-0.2, gain=0.14)
    audio.add_error_buzz(t_fail_stamp, dur=0.36, gain=0.32)
    audio.add_whoosh(t_wrong_end + 0.04, dur=0.46, gain=0.28)

    # Act 3 true simulation audio (meshing gear ticks every 15 deg + apex chimes)
    # Non-linear theta(u) schedule with gentle 0.5x focus slow-down around center crossing (pi/2) and apex (pi)
    def sim_theta(u: float) -> float:
        u = max(0.0, min(1.0, u))
        # Smoothly warp time so wheel moves smoothly and lingers subtly through center & bottom
        w = u - 0.055 * math.sin(4.0 * math.pi * u)
        return 2.0 * math.pi * max(0.0, min(1.0, w))

    # Sample tooth ticks every 15 degrees (24 steps)
    sample_u = np.linspace(0.0, 1.0, 600)
    sample_th = np.array([sim_theta(float(u)) for u in sample_u])
    hit_deg = 15.0
    for step_i in range(1, 25):
        target_rad = math.radians(step_i * hit_deg)
        idx = int(np.searchsorted(sample_th, target_rad))
        if idx < len(sample_u):
            t_hit = t_sim_start + float(sample_u[idx]) * t_sim_dur
            speed_factor = abs(math.sin(target_rad))
            freq = 640.0 + 480.0 * speed_factor
            pan = 0.25 * math.sin(target_rad)
            audio.add_tick(t_hit, freq=freq, dur=0.028, pan=pan, gain=0.20)

    # Harmonic chimes at center crossing (pi/2), bottom apex (pi), second crossing (3pi/2), top return (2pi)
    for target_rad, chime_f in [
        (0.5 * math.pi, 587.33),   # D5
        (1.0 * math.pi, 783.99),   # G5
        (1.5 * math.pi, 880.00),   # A5
        (2.0 * math.pi, 1046.50),  # C6
    ]:
        idx = min(len(sample_u) - 1, int(np.searchsorted(sample_th, target_rad)))
        t_chime = t_sim_start + float(sample_u[idx]) * t_sim_dur
        audio.add_chime(t_chime, freq=chime_f, dur=0.55, pan=0.0, gain=0.26)

    # Act 4 celebration chord on verdict
    audio.add_chord(t_sim_end + 0.04, [523.25, 659.25, 783.99, 1046.50], dur=1.1, gain=0.24)

    wav_path = cache_dir / f"{out_mp4.stem}_audio.wav"
    audio.export_normalized_wav(wav_path)

    # 3. Pre-render static background + Question Header once for fast 60 FPS compositing
    base_bg = draw_blueprint_bg(W, H)
    bottom_hdr = draw_question_header(
        base_bg,
        width=W,
        top_y=135,
        kicker="KINEMATIC PUZZLE  •  SIMULATION PROOF",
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

    # Probe card centers once
    probe = base_bg.copy()
    card_centers = draw_option_cards(probe, cards=puzzle.options, box=cards_box, draw_icon=draw_shape_icon)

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
            # Act 1: Hook TTS + rocking preview + Hand Pointer moving across options -> settling on naive A
            u = t / t_hook_end
            theta = 0.05 * math.sin(2.0 * math.pi * u * 1.5)
            show_intro_arrow = True
            status_text = "PICK YOUR ANSWER BEFORE IT ROLLS"
            status_col = ACCENT_CYAN

            pC = card_centers["C"]
            pB = card_centers["B"]
            pA = card_centers["A"]
            if u < 0.30:
                k = _ease_in_out(u / 0.30)
                hand_pos = (pC[0] + (pB[0] - pC[0]) * k, pC[1] + (pB[1] - pC[1]) * k + 18)
                states["B" if k > 0.6 else "C"] = "hover"
            elif u < 0.65:
                k = _ease_in_out((u - 0.30) / 0.35)
                hand_pos = (pB[0] + (pA[0] - pB[0]) * k, pB[1] + (pA[1] - pB[1]) * k + 18)
                states["A" if k > 0.6 else "B"] = "hover"
            else:
                hand_pos = (pA[0], pA[1] + 18)
                states["A"] = "hover"
                hand_tap = max(0.0, min(1.0, (u - 0.72) / 0.22))

        elif t < t_wrong_end:
            # Act 2: Test naive guess A (Circle) -> fails visibly -> red X
            u = (t - t_hook_end) / t_wrong_dur
            if t < t_fail_stamp:
                u_run = (t - t_hook_end) / (t_fail_stamp - t_hook_end)
                theta = math.radians(125.0) * _ease_in_out(u_run)
                ghost_prog = 0.38 * _ease_in_out(u_run)
                ghost_mismatch = u_run > 0.35
                states["A"] = "testing"
                status_text = "TESTING COMMON GUESS: A (CIRCLE)"
                status_col = ACCENT_GOLD
            else:
                theta = math.radians(125.0)
                ghost_prog = 0.38
                ghost_mismatch = True
                states["A"] = "wrong"
                status_text = "NOT A CIRCLE  •  IT CUTS STRAIGHT THROUGH!"
                status_col = ACCENT_RED

        elif t < t_sim_start:
            # Smooth rewind back to 12 o'clock
            u = (t - t_wrong_end) / t_rewind_dur
            theta = math.radians(125.0) * (1.0 - _ease_in_out(u))
            states["A"] = "wrong"
            status_text = "REWINDING  •  WATCH THE FULL ROLL"
            status_col = ACCENT_CYAN

        elif t < t_sim_end:
            # Act 3: Full 360° orbit with glowing Tusi Couple straight-line trail
            u = (t - t_sim_start) / t_sim_dur
            theta = sim_theta(u)
            n_pts = max(2, int(round(2 + 240 * u)))
            trail_thetas = np.array([sim_theta(float(x)) for x in np.linspace(0.0, u, n_pts)])
            show_all_ghosts = True
            dim_wrongs = _ease_in_out(max(0.0, (u - 0.55) / 0.35))
            states["A"] = "wrong"
            status_text = "SIMULATING TRUE PATH..."
            status_col = ACCENT_CYAN

        else:
            # Act 4: Verdict lock-in
            u = (t - t_sim_end) / t_verdict_dur
            theta = 2.0 * math.pi
            trail_thetas = np.linspace(0.0, 2.0 * math.pi, 240)
            show_all_ghosts = True
            dim_wrongs = 1.0
            states = {"A": "dim", "B": "dim", "C": "correct", "D": "dim"}
            status_text = puzzle.verdict_text
            status_col = ACCENT_GREEN

        paste_supersampled_stage(
            frame,
            stage_box,
            lambda hi, hw, hh: _draw_stage(
                hi, hw, hh,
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
        "duration_sec": round(total_dur, 2),
        "tts_hook_sec": round(tts_dur, 2),
        "total_frames": int(round(total_dur * fps)),
        "fps": fps,
        "correct_key": puzzle.correct_key,
    }
    return out_mp4, meta
