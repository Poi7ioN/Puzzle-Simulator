"""Hook-only Neural TTS helper using edge-tts + ffmpeg WAV conversion."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
import subprocess
import wave

import edge_tts
import imageio_ffmpeg
import numpy as np

DEFAULT_VOICE = "en-US-AndrewNeural"
SAMPLE_RATE = 44100


def _cache_key(text: str, voice: str, rate: str) -> str:
    return hashlib.sha256(f"{voice}|{rate}|{text.strip()}".encode("utf-8")).hexdigest()[:16]


async def _synth_mp3(text: str, out_mp3: Path, voice: str, rate: str) -> None:
    comm = edge_tts.Communicate(text=text.strip(), voice=voice, rate=rate)
    await comm.save(str(out_mp3))


def synthesize_hook_tts(
    text: str,
    cache_dir: Path,
    *,
    voice: str = DEFAULT_VOICE,
    rate: str = "+6%",
    sample_rate: int = SAMPLE_RATE,
) -> tuple[np.ndarray, float]:
    """Generate (or load cached) stereo float32 audio array in [-1, 1] and duration in seconds."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = _cache_key(text, voice, rate)
    mp3_path = cache_dir / f"tts_{key}.mp3"
    wav_path = cache_dir / f"tts_{key}.wav"

    if not wav_path.exists():
        if not mp3_path.exists():
            asyncio.run(_synth_mp3(text, mp3_path, voice=voice, rate=rate))
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(mp3_path),
            "-ac",
            "2",
            "-ar",
            str(sample_rate),
            "-af",
            "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,areverse,silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,areverse",
            str(wav_path),
        ]
        subprocess.run(cmd, check=True)

    with wave.open(str(wav_path), "rb") as wf:
        n_frames = wf.getnframes()
        n_channels = wf.getnchannels()
        raw = wf.readframes(n_frames)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if n_channels == 2:
        arr = arr.reshape(-1, 2)
    else:
        arr = np.column_stack([arr, arr])
    duration = len(arr) / float(sample_rate)
    return arr, duration
