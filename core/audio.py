"""Procedural stereo .wav foley & musical hit synthesizer + ffmpeg loudness normalization."""

from __future__ import annotations

from pathlib import Path
import subprocess
import wave

import imageio_ffmpeg
import numpy as np

SAMPLE_RATE = 44100


class AudioTrack:
    """Stereo float32 sample timeline supporting sample-accurate event mixing."""

    def __init__(self, duration_sec: float, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.duration_sec = float(duration_sec)
        self.n_samples = int(round(duration_sec * sample_rate))
        self.buf = np.zeros((self.n_samples, 2), dtype=np.float32)

    def add_stereo(self, start_sec: float, samples: np.ndarray, gain: float = 1.0) -> None:
        if len(samples) == 0:
            return
        idx = int(round(start_sec * self.sample_rate))
        if idx >= self.n_samples:
            return
        src_start = max(0, -idx)
        dst_start = max(0, idx)
        avail = min(len(samples) - src_start, self.n_samples - dst_start)
        if avail <= 0:
            return
        self.buf[dst_start : dst_start + avail] += samples[src_start : src_start + avail] * gain

    def add_mono(self, start_sec: float, mono: np.ndarray, pan: float = 0.0, gain: float = 1.0) -> None:
        """Mix a mono array with stereo pan in [-1.0 (left), +1.0 (right)]."""
        p = max(-1.0, min(1.0, float(pan)))
        left_g = np.sqrt(0.5 * (1.0 - p))
        right_g = np.sqrt(0.5 * (1.0 + p))
        stereo = np.column_stack([mono * left_g, mono * right_g]).astype(np.float32)
        self.add_stereo(start_sec, stereo, gain=gain)

    def add_tick(self, time_sec: float, freq: float = 1200.0, dur: float = 0.032, pan: float = 0.0, gain: float = 0.25) -> None:
        t = np.linspace(0.0, dur, int(self.sample_rate * dur), endpoint=False, dtype=np.float32)
        env = np.exp(-t * 110.0) * (1.0 - np.exp(-t * 900.0))
        sig = (np.sin(2.0 * np.pi * freq * t) + 0.35 * np.sin(2.0 * np.pi * freq * 2.1 * t)) * env
        self.add_mono(time_sec, sig, pan=pan, gain=gain)

    def add_chime(self, time_sec: float, freq: float = 523.25, dur: float = 0.45, pan: float = 0.0, gain: float = 0.32) -> None:
        t = np.linspace(0.0, dur, int(self.sample_rate * dur), endpoint=False, dtype=np.float32)
        attack = np.minimum(1.0, t / 0.008)
        decay = np.exp(-t * 6.5)
        sig = (
            0.70 * np.sin(2.0 * np.pi * freq * t)
            + 0.22 * np.sin(2.0 * np.pi * freq * 2.0 * t)
            + 0.08 * np.sin(2.0 * np.pi * freq * 3.0 * t)
        ) * attack * decay
        self.add_mono(time_sec, sig, pan=pan, gain=gain)

    def add_error_buzz(self, time_sec: float, dur: float = 0.34, gain: float = 0.30) -> None:
        t = np.linspace(0.0, dur, int(self.sample_rate * dur), endpoint=False, dtype=np.float32)
        env = np.minimum(1.0, t / 0.01) * np.exp(-t * 6.0)
        f1 = 165.0 - 35.0 * (t / dur)
        sig = (0.65 * np.sin(2.0 * np.pi * f1 * t) + 0.35 * np.sin(2.0 * np.pi * (f1 * 1.414) * t)) * env
        self.add_mono(time_sec, sig, pan=0.0, gain=gain)

    def add_whoosh(self, time_sec: float, dur: float = 0.42, gain: float = 0.24, seed: int = 7) -> None:
        rng = np.random.default_rng(seed)
        n = int(self.sample_rate * dur)
        t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
        noise = rng.normal(0.0, 1.0, n).astype(np.float32)
        # Simple moving-average smoothing swept over time for a clean air-whoosh
        smooth = np.convolve(noise, np.ones(18, dtype=np.float32) / 18.0, mode="same")
        sweep = np.sin(2.0 * np.pi * (180.0 + 520.0 * t) * (t * dur))
        env = np.sin(np.pi * t) ** 1.4
        sig = (0.65 * smooth + 0.35 * sweep) * env
        self.add_mono(time_sec, sig, pan=0.0, gain=gain)

    def add_chord(self, time_sec: float, freqs: list[float], dur: float = 0.85, gain: float = 0.24) -> None:
        for i, f in enumerate(freqs):
            pan = -0.35 + 0.7 * (i / max(1, len(freqs) - 1))
            self.add_chime(time_sec + i * 0.035, freq=f, dur=dur, pan=pan, gain=gain / max(1.0, np.sqrt(len(freqs) * 0.55)))

    def export_normalized_wav(self, out_wav: Path, *, raw_wav: Path | None = None) -> Path:
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        tmp_raw = raw_wav or out_wav.with_name(f"{out_wav.stem}_raw.wav")
        # Soft-limit before ffmpeg loudnorm to prevent hard clipping
        clipped = np.tanh(self.buf * 0.95) * 0.92
        pcm = np.clip(clipped * 32767.0, -32767, 32767).astype(np.int16)

        with wave.open(str(tmp_raw), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm.tobytes())

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(tmp_raw),
            "-af",
            "loudnorm=I=-14:TP=-1.0:LRA=9",
            "-ar",
            str(self.sample_rate),
            "-ac",
            "2",
            str(out_wav),
        ]
        subprocess.run(cmd, check=True)
        if raw_wav is None and tmp_raw.exists():
            tmp_raw.unlink()
        return out_wav
