"""Demo #1 runner: generate 4:5 Question PNG and 9:16 60 FPS Solution Reel for Rolling Curves."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engines.rolling_curves import build_tusi_couple_puzzle, render_question_image, render_solution_reel


def main() -> None:
    t0 = time.perf_counter()
    out_dir = ROOT / "output"
    cache_dir = ROOT / "cache"

    puzzle = build_tusi_couple_puzzle()
    q_png = out_dir / "demo_01_rolling_curves_question.png"
    r_mp4 = out_dir / "demo_01_rolling_curves_reel.mp4"

    render_question_image(puzzle, q_png)
    t_img = time.perf_counter()
    _, meta = render_solution_reel(puzzle, r_mp4, cache_dir=cache_dir, fps=60)
    t_vid = time.perf_counter()

    summary = {
        "question_png": str(q_png),
        "reel_mp4": str(r_mp4),
        "image_render_sec": round(t_img - t0, 2),
        "video_render_sec": round(t_vid - t_img, 2),
        **meta,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
