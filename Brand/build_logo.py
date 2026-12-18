"""Render the Puzzle Simulator isometric PS puzzle-cube logo (transparent + profile avatar)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

BRAND_DIR = Path(__file__).resolve().parent

CYAN = "#22B8F0"
GOLD = "#FBBF24"
TOP_ICE = "#E6EFFC"
INK = "#0D1522"


def _top_knob_path(center_uv: tuple[float, float], r_knob: float = 0.12) -> str:
    """Create a circle-looking puzzle knob lying in the isometric Top Face plane,
    expressed in root coordinates or wait - let's generate root points directly!"""
    return ""


def build_svg() -> str:
    cx, cy = 512.0, 512.0
    R = 372.0  # 744px tall inside 1024px -> 140px (13.7%) circle-safe margin top & bottom
    dx = R * math.cos(math.radians(30.0))
    dy = R * math.sin(math.radians(30.0))

    v_top = (cx, cy - R)
    v_ctr = (cx, cy)
    v_tl = (cx - dx, cy - dy)
    v_tr = (cx + dx, cy - dy)
    v_bl = (cx - dx, cy + dy)
    v_br = (cx + dx, cy + dy)
    v_bot = (cx, cy + R)

    def pt(p: tuple[float, float]) -> str:
        return f"{p[0]:.2f},{p[1]:.2f}"

    def left_pt(u: float, v: float) -> tuple[float, float]:
        return (v_tl[0] + u * dx, v_tl[1] + u * dy + v * R)

    def right_pt(u: float, v: float) -> tuple[float, float]:
        return (v_ctr[0] + u * dx, v_ctr[1] - u * dy + v * R)

    # Left face affine transform: (u in [0,1] left->center, v in [0,1] top->bot)
    m_left = f"matrix({dx:.4f} {dy:.4f} 0 {R:.4f} {v_tl[0]:.4f} {v_tl[1]:.4f})"
    # Right face affine transform: (u in [0,1] center->right, v in [0,1] top->bot)
    m_right = f"matrix({dx:.4f} {-dy:.4f} 0 {R:.4f} {v_ctr[0]:.4f} {v_ctr[1]:.4f})"

    # P path in left-face space: top sits cleanly along v = 0.0 (flush with ridge -> no weird step!),
    # leaving 16% cyan margin on left (u=0.16) and right (u=0.84)
    p_outer = """
      M 0.17 0.85
      L 0.17 0.00
      L 0.56 0.00
      C 0.75 0.02, 0.84 0.12, 0.84 0.27
      C 0.84 0.43, 0.73 0.53, 0.52 0.53
      L 0.37 0.53
      L 0.37 0.85
      Z
    """
    p_hole = """
      M 0.37 0.16
      L 0.37 0.38
      L 0.52 0.38
      C 0.60 0.38, 0.64 0.33, 0.64 0.27
      C 0.64 0.20, 0.60 0.16, 0.52 0.16
      Z
    """

    # Round puzzle knob protruding from Left ridge (u=0.45..0.57, v=0) perpendicular-ish into Top Face
    # In root coords, moving from left ridge into Top Face = vector (+0.866, -0.5) * dist, or pure upward-right
    # Let's build an exact smooth puzzle knob in root coords!
    def build_top_knob(anchor_fn, u_mid: float, dir_x: float, dir_y: float) -> tuple[str, tuple[float, float], tuple[float, float]]:
        p_a = anchor_fn(u_mid - 0.068, 0.0)
        p_b = anchor_fn(u_mid + 0.068, 0.0)
        nx, ny = dir_x, dir_y
        tx, ty = -ny, nx
        mid = ((p_a[0] + p_b[0]) * 0.5, (p_a[1] + p_b[1]) * 0.5)
        neck_in_a = (mid[0] - tx * 13 + nx * 17, mid[1] - ty * 13 + ny * 17)
        neck_in_b = (mid[0] + tx * 13 + nx * 17, mid[1] + ty * 13 + ny * 17)
        bulb_c = (mid[0] + nx * 50, mid[1] + ny * 50)
        r_b = 33.0
        # Open-base path (no bottom stroke across ridge!) + separate fill polygon
        d_stroke = (
            f"M {p_a[0]:.2f} {p_a[1]:.2f} "
            f"C {p_a[0] + nx * 10:.2f} {p_a[1] + ny * 10:.2f}, {neck_in_a[0] - nx * 4:.2f} {neck_in_a[1] - ny * 4:.2f}, {neck_in_a[0]:.2f} {neck_in_a[1]:.2f} "
            f"C {bulb_c[0] - tx * r_b * 1.15 - nx * 12:.2f} {bulb_c[1] - ty * r_b * 1.15 - ny * 12:.2f}, "
            f"{bulb_c[0] - tx * r_b * 1.15 + nx * r_b * 0.85:.2f} {bulb_c[1] - ty * r_b * 1.15 + ny * r_b * 0.85:.2f}, "
            f"{bulb_c[0] + nx * r_b:.2f} {bulb_c[1] + ny * r_b:.2f} "
            f"C {bulb_c[0] + tx * r_b * 1.15 + nx * r_b * 0.85:.2f} {bulb_c[1] + ty * r_b * 1.15 + ny * r_b * 0.85:.2f}, "
            f"{bulb_c[0] + tx * r_b * 1.15 - nx * 12:.2f} {bulb_c[1] + ty * r_b * 1.15 - ny * 12:.2f}, "
            f"{neck_in_b[0]:.2f} {neck_in_b[1]:.2f} "
            f"C {neck_in_b[0] - nx * 4:.2f} {neck_in_b[1] - ny * 4:.2f}, {p_b[0] + nx * 10:.2f} {p_b[1] + ny * 10:.2f}, {p_b[0]:.2f} {p_b[1]:.2f}"
        )
        return d_stroke, p_a, p_b

    # Left top ridge points from V_tl -> V_ctr; normal into Top Face is (+0.5, -0.866)
    knob_p_d, kp_a, kp_b = build_top_knob(left_pt, 0.43, 0.5, -0.8660254)
    # Right top ridge points from V_ctr -> V_tr; normal into Top Face is (-0.5, -0.866)
    knob_s_d, ks_a, ks_b = build_top_knob(right_pt, 0.52, -0.5, -0.8660254)

    # S path in right-face space: clean balanced margins u in [0.16, 0.84], v in [0.10, 0.85],
    # smooth top curve kissing v = 0.0 around u = 0.52 where the Cyan top knob rises!
    s_path = """
      M 0.78 0.24
      C 0.76 0.14, 0.66 0.03, 0.50 0.03
      C 0.30 0.03, 0.17 0.14, 0.17 0.29
      C 0.17 0.43, 0.29 0.50, 0.48 0.53
      C 0.60 0.55, 0.65 0.59, 0.65 0.65
      C 0.65 0.71, 0.59 0.75, 0.49 0.75
      C 0.38 0.75, 0.32 0.70, 0.30 0.61
      L 0.15 0.65
      C 0.17 0.80, 0.31 0.88, 0.50 0.88
      C 0.71 0.88, 0.84 0.78, 0.84 0.62
      C 0.84 0.48, 0.73 0.41, 0.53 0.38
      C 0.41 0.36, 0.36 0.32, 0.36 0.27
      C 0.36 0.21, 0.42 0.17, 0.50 0.17
      C 0.58 0.17, 0.63 0.21, 0.64 0.28
      Z
    """

    # Wait: S's top curve touches v=0.03, while knob_s starts at v=0.0 along ridge!
    # Let's make S's top arc touch v=0.0 cleanly at u=0.45..0.59 so knob_s merges seamlessly with S!
    s_path_flush = """
      M 0.80 0.24
      C 0.78 0.11, 0.67 0.00, 0.50 0.00
      C 0.31 0.00, 0.17 0.12, 0.17 0.28
      C 0.17 0.42, 0.29 0.49, 0.48 0.52
      C 0.60 0.54, 0.65 0.58, 0.65 0.64
      C 0.65 0.70, 0.59 0.74, 0.49 0.74
      C 0.38 0.74, 0.32 0.69, 0.30 0.60
      L 0.15 0.64
      C 0.17 0.79, 0.31 0.87, 0.50 0.87
      C 0.71 0.87, 0.84 0.77, 0.84 0.61
      C 0.84 0.47, 0.73 0.40, 0.53 0.37
      C 0.41 0.35, 0.36 0.31, 0.36 0.26
      C 0.36 0.20, 0.42 0.16, 0.50 0.16
      C 0.58 0.16, 0.63 0.20, 0.65 0.27
      Z
    """

    seam_tab_left = """
      M 1.05 0.62
      L 0.94 0.62
      C 0.90 0.62, 0.88 0.56, 0.81 0.56
      C 0.74 0.56, 0.69 0.62, 0.69 0.70
      C 0.69 0.78, 0.74 0.84, 0.81 0.84
      C 0.88 0.84, 0.90 0.78, 0.94 0.78
      L 1.05 0.78
      Z
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  <defs>
    <clipPath id="clipLeft">
      <polygon points="{pt(v_tl)} {pt(v_ctr)} {pt(v_bot)} {pt(v_bl)}" />
    </clipPath>
    <clipPath id="clipRight">
      <polygon points="{pt(v_ctr)} {pt(v_tr)} {pt(v_br)} {pt(v_bot)}" />
    </clipPath>
    <clipPath id="clipCube">
      <polygon points="{pt(v_top)} {pt(v_tr)} {pt(v_br)} {pt(v_bot)} {pt(v_bl)} {pt(v_tl)}" />
    </clipPath>
  </defs>

  <g clip-path="url(#clipCube)">
    <!-- 3 Cube Faces -->
    <polygon points="{pt(v_top)} {pt(v_tr)} {pt(v_ctr)} {pt(v_tl)}" fill="{TOP_ICE}" />
    <polygon points="{pt(v_tl)} {pt(v_ctr)} {pt(v_bot)} {pt(v_bl)}" fill="{CYAN}" />
    <polygon points="{pt(v_ctr)} {pt(v_tr)} {pt(v_br)} {pt(v_bot)}" fill="{GOLD}" />

    <!-- Center vertical spine -->
    <line x1="{v_ctr[0]:.2f}" y1="{v_ctr[1]:.2f}" x2="{v_bot[0]:.2f}" y2="{v_bot[1]:.2f}"
          stroke="{INK}" stroke-width="15" stroke-linecap="round" />

    <!-- Interlocking center seam tab (Right Gold -> Left Cyan) -->
    <g clip-path="url(#clipLeft)">
      <g transform="{m_left}">
        <path d="{seam_tab_left}" fill="{GOLD}" stroke="{INK}" stroke-width="14"
              stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
      </g>
    </g>
    <line x1="{v_ctr[0]:.2f}" y1="{v_ctr[1] + 0.62 * R + 7:.2f}" x2="{v_ctr[0]:.2f}" y2="{v_ctr[1] + 0.78 * R - 7:.2f}"
          stroke="{GOLD}" stroke-width="18" stroke-linecap="butt" />

    <!-- Top ridges split cleanly around P & S puzzle-knob openings (zero overlap/smudge) -->
    <line x1="{v_tl[0]:.2f}" y1="{v_tl[1]:.2f}" x2="{kp_a[0]:.2f}" y2="{kp_a[1]:.2f}"
          stroke="{INK}" stroke-width="15" stroke-linecap="round" />
    <line x1="{kp_b[0]:.2f}" y1="{kp_b[1]:.2f}" x2="{v_ctr[0]:.2f}" y2="{v_ctr[1]:.2f}"
          stroke="{INK}" stroke-width="15" stroke-linecap="round" />
    <line x1="{v_ctr[0]:.2f}" y1="{v_ctr[1]:.2f}" x2="{ks_a[0]:.2f}" y2="{ks_a[1]:.2f}"
          stroke="{INK}" stroke-width="15" stroke-linecap="round" />
    <line x1="{ks_b[0]:.2f}" y1="{ks_b[1]:.2f}" x2="{v_tr[0]:.2f}" y2="{v_tr[1]:.2f}"
          stroke="{INK}" stroke-width="15" stroke-linecap="round" />

    <!-- Left Face: Gold P clipped cleanly inside Left Face + open-base round Gold top knob -->
    <g clip-path="url(#clipLeft)">
      <g transform="{m_left}">
        <path d="{p_outer}" fill="{GOLD}" stroke="{INK}" stroke-width="14"
              stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
        <path d="{p_hole}" fill="{CYAN}" stroke="{INK}" stroke-width="14"
              stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
      </g>
    </g>
    <path d="{knob_p_d} L {kp_b[0] - 4:.2f} {kp_b[1] + 12:.2f} L {kp_a[0] + 4:.2f} {kp_a[1] + 12:.2f} Z"
          fill="{GOLD}" stroke="none" />
    <path d="{knob_p_d}" fill="none" stroke="{INK}" stroke-width="14" stroke-linejoin="round" stroke-linecap="round" />

    <!-- Right Face: Cyan S clipped inside Right Face + open-base round Cyan top knob -->
    <g clip-path="url(#clipRight)">
      <g transform="{m_right}">
        <path d="{s_path_flush}" fill="{CYAN}" stroke="{INK}" stroke-width="14"
              stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
      </g>
    </g>
    <path d="{knob_s_d} L {ks_b[0] - 4:.2f} {ks_b[1] + 12:.2f} L {ks_a[0] + 4:.2f} {ks_a[1] + 12:.2f} Z"
          fill="{CYAN}" stroke="none" />
    <path d="{knob_s_d}" fill="none" stroke="{INK}" stroke-width="14" stroke-linejoin="round" stroke-linecap="round" />
  </g>

  <!-- Crisp Outer Hexagon Border -->
  <polygon points="{pt(v_top)} {pt(v_tr)} {pt(v_br)} {pt(v_bot)} {pt(v_bl)} {pt(v_tl)}"
           fill="none" stroke="{INK}" stroke-width="16" stroke-linejoin="round" stroke-linecap="round" />
</svg>
"""


def main() -> None:
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    svg_str = build_svg()
    svg_path = BRAND_DIR / "PuzzleSimulator_Logo.svg"
    svg_path.write_text(svg_str, encoding="utf-8")

    trans_png = BRAND_DIR / "PuzzleSimulator_Logo_Transparent.png"
    profile_png = BRAND_DIR / "PuzzleSimulator_Profile.png"

    html = f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:transparent;overflow:hidden;">{svg_str}</body></html>"""

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1024, "height": 1024}, device_scale_factor=2)
        page.set_content(html)
        raw_hi = BRAND_DIR / "_tmp_hi.png"
        page.screenshot(path=str(raw_hi), omit_background=True)
        browser.close()

    with Image.open(raw_hi) as im:
        logo = im.convert("RGBA").resize((1024, 1024), Image.Resampling.LANCZOS)
    logo.save(trans_png, format="PNG")
    raw_hi.unlink(missing_ok=True)

    # Facebook Profile Pic on Deep Blueprint Navy (#0A1120) with subtle CAD grid
    bg = Image.new("RGBA", (1024, 1024), (10, 17, 32, 255))
    d = ImageDraw.Draw(bg)
    for x in range(0, 1024, 64):
        col = (28, 46, 82, 255) if (x % 256 == 0) else (18, 30, 56, 255)
        d.line([(x, 0), (x, 1024)], fill=col, width=2)
    for y in range(0, 1024, 64):
        col = (28, 46, 82, 255) if (y % 256 == 0) else (18, 30, 56, 255)
        d.line([(0, y), (1024, y)], fill=col, width=2)
    profile = Image.alpha_composite(bg, logo).convert("RGB")
    profile.save(profile_png, format="PNG")
    print("Saved:", trans_png, profile_png)


if __name__ == "__main__":
    main()
