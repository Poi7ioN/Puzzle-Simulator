"""Headless 60 FPS video encoder piping RGB frames + stereo WAV directly to ffmpeg."""

from __future__ import annotations

from pathlib import Path
import subprocess
from typing import Callable

import imageio_ffmpeg
from PIL import Image


def render_reel_mp4(
    out_mp4: Path,
    wav_path: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    duration_sec: float,
    render_frame: Callable[[int, float], Image.Image],
) -> Path:
    """Stream `render_frame(frame_idx, time_sec)` frames directly to ffmpeg and mux `wav_path`."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    total_frames = int(round(duration_sec * fps))

    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-i",
        str(wav_path),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-shortest",
        str(out_mp4),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for idx in range(total_frames):
            t = idx / float(fps)
            img = render_frame(idx, t)
            if img.mode != "RGB":
                img = img.convert("RGB")
            if img.size != (width, height):
                img = img.resize((width, height), Image.Resampling.LANCZOS)
            proc.stdin.write(img.tobytes())
        proc.stdin.close()
    except Exception:
        proc.kill()
        raise
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg exited with code {ret}")
    return out_mp4
