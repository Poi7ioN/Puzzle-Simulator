"""Shared 2x-supersampled Engineering Blueprint visual kit (Question Cards, Reels, Hand Pointer, Glows)."""

from __future__ import annotations

import functools
import math
from pathlib import Path
from typing import Callable, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import BRAND_DIR

# Palette: Deep Engineering Blueprint (high WCAG contrast + vivid glow trails)
BG_NAVY = (10, 17, 32)
BG_CARD = (17, 27, 48)
BG_CARD_DIM = (13, 21, 38)
GRID_MINOR = (22, 35, 62)
GRID_MAJOR = (32, 52, 92)
BORDER_SUBTLE = (48, 76, 126)

TEXT_WHITE = (244, 248, 255)
TEXT_MUTED = (152, 172, 206)
ACCENT_CYAN = (56, 189, 248)
ACCENT_GOLD = (250, 204, 21)
ACCENT_RED = (244, 63, 94)
ACCENT_GREEN = (34, 197, 94)
ACCENT_AMBER = (251, 146, 60)

FONT_DIR = Path("C:/Windows/Fonts")


def load_font(name: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        FONT_DIR / name,
        FONT_DIR / "bahnschrift.ttf",
        FONT_DIR / "segoeuib.ttf",
        FONT_DIR / "arialbd.ttf",
    ]
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def draw_blueprint_bg(width: int, height: int) -> Image.Image:
    """Create a crisp engineering blueprint background with minor/major grid & corner ticks."""
    img = Image.new("RGB", (width, height), BG_NAVY)
    draw = ImageDraw.Draw(img)

    step_minor = 36
    step_major = 144
    for x in range(0, width, step_minor):
        col = GRID_MAJOR if (x % step_major == 0) else GRID_MINOR
        draw.line([(x, 0), (x, height)], fill=col, width=1)
    for y in range(0, height, step_minor):
        col = GRID_MAJOR if (y % step_major == 0) else GRID_MINOR
        draw.line([(0, y), (width, y)], fill=col, width=1)

    # Subtle radial vignette via numpy so center pops
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:height, 0:width]
    nx = (xx - width * 0.5) / (width * 0.6)
    ny = (yy - height * 0.45) / (height * 0.6)
    vig = np.clip(1.0 - 0.24 * (nx * nx + ny * ny), 0.72, 1.0)[..., None]
    arr *= vig
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    # Subtle corner registration marks
    d2 = ImageDraw.Draw(out)
    m = 28
    arm = 24
    for cx, cy, sx, sy in [(m, m, 1, 1), (width - m, m, -1, 1), (m, height - m, 1, -1), (width - m, height - m, -1, -1)]:
        d2.line([(cx, cy), (cx + sx * arm, cy)], fill=BORDER_SUBTLE, width=2)
        d2.line([(cx, cy), (cx, cy + sy * arm)], fill=BORDER_SUBTLE, width=2)
    return out


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    center_x: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
) -> tuple[float, float, float, float]:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = center_x - tw * 0.5 - bbox[0]
    ty = y - bbox[1]
    draw.text((tx, ty), text, font=font, fill=fill)
    return (center_x - tw * 0.5, y, center_x + tw * 0.5, y + th)


def draw_question_header(
    canvas: Image.Image,
    *,
    width: int,
    top_y: int,
    kicker: str,
    line1: str,
    line2: str,
    highlight_word: str = "",
    highlight_color: tuple[int, int, int] = ACCENT_GOLD,
    scale_factor: float = 1.0,
) -> int:
    """Draw a sharp 2-line question header with highlighted keyword. Returns bottom y."""
    draw = ImageDraw.Draw(canvas)
    f_kicker = load_font("consolab.ttf", int(round(22 * scale_factor)))
    f_main = load_font("bahnschrift.ttf", int(round(46 * scale_factor)))
    f_sub = load_font("bahnschrift.ttf", int(round(50 * scale_factor)))

    # Kicker pill
    kb = draw.textbbox((0, 0), kicker, font=f_kicker)
    kw = (kb[2] - kb[0]) + int(34 * scale_factor)
    kh = (kb[3] - kb[1]) + int(16 * scale_factor)
    kx0 = (width - kw) // 2
    draw.rounded_rectangle(
        [kx0, top_y, kx0 + kw, top_y + kh],
        radius=kh // 2,
        fill=(18, 36, 66),
        outline=ACCENT_CYAN,
        width=2,
    )
    draw_centered_text(draw, width * 0.5, top_y + int(7 * scale_factor), kicker, f_kicker, ACCENT_CYAN)

    y1 = top_y + kh + int(18 * scale_factor)
    draw_centered_text(draw, width * 0.5, y1, line1, f_main, TEXT_WHITE)

    y2 = y1 + int(56 * scale_factor)
    if highlight_word and highlight_word in line2:
        parts = line2.split(highlight_word, 1)
        b_full = draw.textbbox((0, 0), line2, font=f_sub)
        total_w = b_full[2] - b_full[0]
        cur_x = width * 0.5 - total_w * 0.5
        for seg, col in [(parts[0], TEXT_WHITE), (highlight_word, highlight_color), (parts[1], TEXT_WHITE)]:
            if not seg:
                continue
            sb = draw.textbbox((0, 0), seg, font=f_sub)
            draw.text((cur_x - sb[0], y2 - sb[1]), seg, font=f_sub, fill=col)
            cur_x += sb[2] - sb[0] + int(3 * scale_factor)
    else:
        draw_centered_text(draw, width * 0.5, y2, line2, f_sub, TEXT_WHITE)

    return y2 + int(62 * scale_factor)


def draw_option_cards(
    canvas: Image.Image,
    *,
    cards: Sequence[dict],
    box: tuple[int, int, int, int],
    draw_icon: Callable[[ImageDraw.ImageDraw, tuple[int, int, int, int], str, tuple[int, int, int]], None],
    states: dict[str, str] | None = None,
) -> dict[str, tuple[int, int]]:
    """Draw 2x2 A/B/C/D cards inside `box` = (x0, y0, x1, y1).

    `states` maps option key ('A'..'D') to one of:
      'normal', 'hover', 'testing', 'wrong', 'correct', 'dim'
    Returns center (cx, cy) of each card for animated hand targeting.
    """
    states = states or {}
    x0, y0, x1, y1 = box
    gap_x = 22
    gap_y = 20
    cw = (x1 - x0 - gap_x) // 2
    ch = (y1 - y0 - gap_y) // 2

    f_badge = load_font("bahnschrift.ttf", 34)
    f_label = load_font("bahnschrift.ttf", 33)
    f_tag = load_font("consolab.ttf", 20)

    draw = ImageDraw.Draw(canvas)
    centers: dict[str, tuple[int, int]] = {}

    for idx, item in enumerate(cards):
        col_i = idx % 2
        row_i = idx // 2
        cx0 = x0 + col_i * (cw + gap_x)
        cy0 = y0 + row_i * (ch + gap_y)
        cx1 = cx0 + cw
        cy1 = cy0 + ch
        key = item["key"]
        centers[key] = ((cx0 + cx1) // 2, (cy0 + cy1) // 2)

        st = states.get(key, "normal")
        fill = BG_CARD
        outline = BORDER_SUBTLE
        border_w = 3
        badge_bg = (28, 45, 78)
        badge_fg = ACCENT_CYAN
        label_fg = TEXT_WHITE
        icon_fg = TEXT_WHITE
        tag_text = ""
        tag_fg = TEXT_MUTED

        if st == "hover":
            fill = (24, 42, 74)
            outline = ACCENT_CYAN
            border_w = 4
            badge_bg = ACCENT_CYAN
            badge_fg = BG_NAVY
        elif st == "testing":
            fill = (36, 36, 22)
            outline = ACCENT_GOLD
            border_w = 5
            badge_bg = ACCENT_GOLD
            badge_fg = BG_NAVY
            icon_fg = ACCENT_GOLD
            tag_text = "TESTING..."
            tag_fg = ACCENT_GOLD
        elif st == "wrong":
            fill = (48, 18, 28)
            outline = ACCENT_RED
            border_w = 5
            badge_bg = ACCENT_RED
            badge_fg = TEXT_WHITE
            label_fg = (255, 195, 205)
            icon_fg = ACCENT_RED
            tag_text = "NOPE"
            tag_fg = ACCENT_RED
        elif st == "correct":
            fill = (16, 48, 34)
            outline = ACCENT_GREEN
            border_w = 6
            badge_bg = ACCENT_GREEN
            badge_fg = BG_NAVY
            label_fg = (220, 255, 232)
            icon_fg = ACCENT_GREEN
            tag_text = "CORRECT"
            tag_fg = ACCENT_GREEN
        elif st == "dim":
            fill = BG_CARD_DIM
            outline = (30, 44, 70)
            border_w = 2
            badge_bg = (20, 30, 52)
            badge_fg = (95, 115, 145)
            label_fg = (105, 125, 155)
            icon_fg = (105, 125, 155)

        draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=22, fill=fill, outline=outline, width=border_w)

        # Option letter pill on left
        bs = 50
        bx0 = cx0 + 16
        by0 = (cy0 + cy1 - bs) // 2
        draw.rounded_rectangle([bx0, by0, bx0 + bs, by0 + bs], radius=14, fill=badge_bg)
        lb = draw.textbbox((0, 0), key, font=f_badge)
        draw.text(
            (bx0 + bs * 0.5 - (lb[2] - lb[0]) * 0.5 - lb[0], by0 + bs * 0.5 - (lb[3] - lb[1]) * 0.5 - lb[1]),
            key,
            font=f_badge,
            fill=badge_fg,
        )

        # Mini icon box
        ix0 = bx0 + bs + 14
        isize = min(68, ch - 44)
        iy0 = (cy0 + cy1 - isize) // 2
        draw_icon(draw, (ix0, iy0, ix0 + isize, iy0 + isize), item["shape"], icon_fg)

        # Option text (auto-shrink so long labels never cross card right edge)
        tx = ix0 + isize + 14
        max_tw = (cx1 - 16) - tx
        lbl = item["label"]
        sz = 32
        f_fit = load_font("bahnschrift.ttf", sz)
        tb = draw.textbbox((0, 0), lbl, font=f_fit)
        while (tb[2] - tb[0]) > max_tw and sz > 18:
            sz -= 2
            f_fit = load_font("bahnschrift.ttf", sz)
            tb = draw.textbbox((0, 0), lbl, font=f_fit)
        ty = (cy0 + cy1) * 0.5 - (tb[3] - tb[1]) * 0.5 - tb[1] - (11 if tag_text else 0)
        draw.text((tx - tb[0], ty), lbl, font=f_fit, fill=label_fg)

        if tag_text:
            draw.text((tx, ty + (tb[3] - tb[1]) + 10), tag_text, font=f_tag, fill=tag_fg)

    return centers


def render_pointer_hand(
    canvas: Image.Image,
    x: float,
    y: float,
    *,
    scale: float = 1.0,
    tap_progress: float = 0.0,
) -> None:
    """Overlay a clean Gardenscapes-style white pointing hand cursor with tap ripple."""
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    # Tap ripple ring when clicking/hovering
    if tap_progress > 0.0:
        rr = (16.0 + 38.0 * tap_progress) * scale
        alpha = int(round(220 * (1.0 - tap_progress)))
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(56, 189, 248, alpha), width=max(2, int(4 * scale)))

    # Hand silhouette rotated slightly (-22 deg look) anchored with fingertip at (x, y)
    s = 1.05 * scale * (1.0 - 0.12 * math.sin(math.pi * tap_progress))
    # Polygon points relative to fingertip (0, 0)
    pts_rel = [
        (0, 0),         # index tip
        (13, 4),        # index right
        (18, 34),       # knuckle 1
        (29, 28),       # middle finger top
        (37, 34),
        (37, 45),
        (48, 36),       # ring finger top
        (56, 42),
        (53, 55),
        (63, 48),       # pinky top
        (70, 56),
        (62, 84),       # outer palm
        (44, 102),      # wrist right
        (8, 102),       # wrist left
        (-4, 78),       # thumb base
        (-24, 60),      # thumb tip
        (-22, 49),
        (-10, 50),
        (-6, 56),
        (-8, 6),        # index left
    ]
    pts = [(x + px * s, y + py * s) for px, py in pts_rel]

    # Soft drop shadow
    shadow_pts = [(px + 6 * s, py + 8 * s) for px, py in pts]
    d.polygon(shadow_pts, fill=(0, 0, 0, 120))
    # Crisp white glove fill + dark navy outline
    d.polygon(pts, fill=(250, 252, 255, 255), outline=(15, 23, 42, 255))
    # Re-stroke crisp border at thickness 3
    d.line(pts + [pts[0]], fill=(15, 23, 42, 255), width=max(2, int(round(3.5 * s))), joint="curve")

    # Cuff band
    cuff = [
        (x + 6 * s, y + 100 * s),
        (x + 46 * s, y + 100 * s),
        (x + 48 * s, y + 116 * s),
        (x + 4 * s, y + 116 * s),
    ]
    d.polygon(cuff, fill=(56, 189, 248, 255), outline=(15, 23, 42, 255))
    d.line(cuff + [cuff[0]], fill=(15, 23, 42, 255), width=max(2, int(round(3 * s))))

    if canvas.mode != "RGBA":
        base = canvas.convert("RGBA")
        out = Image.alpha_composite(base, overlay)
        canvas.paste(out.convert("RGB"))
    else:
        canvas.alpha_composite(overlay)


def draw_status_pill(
    canvas: Image.Image,
    *,
    center_x: float,
    y: float,
    text: str,
    accent: tuple[int, int, int],
    scale: float = 1.0,
) -> None:
    draw = ImageDraw.Draw(canvas)
    font = load_font("bahnschrift.ttf", int(round(32 * scale)))
    b = draw.textbbox((0, 0), text, font=font)
    pw = (b[2] - b[0]) + int(48 * scale)
    ph = (b[3] - b[1]) + int(24 * scale)
    x0 = center_x - pw * 0.5
    draw.rounded_rectangle([x0, y, x0 + pw, y + ph], radius=ph // 2, fill=(14, 24, 44), outline=accent, width=3)
    draw_centered_text(draw, center_x, y + int(11 * scale), text, font, accent)


def paste_supersampled_stage(
    canvas: Image.Image,
    stage_box: tuple[int, int, int, int],
    draw_stage_2x: Callable[[Image.Image, int, int], None],
) -> None:
    """Render stage at 2x RGBA resolution, downscale LANCZOS, and alpha-composite onto canvas."""
    x0, y0, x1, y1 = stage_box
    w = x1 - x0
    h = y1 - y0
    hi = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    draw_stage_2x(hi, w * 2, h * 2)
    lo = hi.resize((w, h), Image.Resampling.LANCZOS)
    patch = canvas.crop((x0, y0, x1, y1)).convert("RGBA")
    composed = Image.alpha_composite(patch, lo)
    canvas.paste(composed.convert(canvas.mode), (x0, y0))


def add_glow_polyline(
    base_img: Image.Image,
    pts: Sequence[tuple[float, float]],
    color: tuple[int, int, int],
    *,
    core_width: int = 8,
    glow_width: int = 24,
    blur_radius: float = 10.0,
) -> None:
    """Draw an additive-style glowing polyline onto an RGBA/RGB stage image in-place."""
    if len(pts) < 2:
        return
    glow_layer = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow_layer)
    dg.line(list(pts), fill=(*color, 185), width=glow_width, joint="curve")
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    core_layer = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    dc = ImageDraw.Draw(core_layer)
    dc.line(list(pts), fill=(*color, 255), width=core_width, joint="curve")
    dc.line(list(pts), fill=(255, 255, 255, 225), width=max(2, core_width // 2), joint="curve")

    orig_mode = base_img.mode
    composed = Image.alpha_composite(base_img.convert("RGBA"), glow_layer)
    composed = Image.alpha_composite(composed, core_layer)
    if orig_mode == "RGBA":
        base_img.paste(composed)
    else:
        base_img.paste(composed.convert(orig_mode))


@functools.lru_cache(maxsize=4)
def _load_brand_logo(size: int) -> Image.Image | None:
    for name in ("PuzzleSimulatorLogo.png", "PuzzleSimulator_Logo_Transparent.png"):
        p = BRAND_DIR / name
        if p.exists():
            with Image.open(p) as im:
                return im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    return None


def draw_brand_watermark(
    canvas: Image.Image,
    *,
    x: int = 38,
    y: int = 36,
    logo_size: int = 44,
    label: str = "PUZZLE SIMULATOR",
) -> None:
    """Draw a subtle platform-neutral studio mark + name in a corner."""
    logo = _load_brand_logo(logo_size)
    if logo is not None:
        patch = canvas.crop((x, y, x + logo_size, y + logo_size)).convert("RGBA")
        comp = Image.alpha_composite(patch, logo)
        canvas.paste(comp.convert(canvas.mode), (x, y))
        tx = x + logo_size + 12
    else:
        tx = x
    draw = ImageDraw.Draw(canvas)
    font = load_font("bahnschrift.ttf", 22)
    b = draw.textbbox((0, 0), label, font=font)
    ty = y + (logo_size - (b[3] - b[1])) * 0.5 - b[1]
    draw.text((tx, ty), label, font=font, fill=(176, 196, 230))
