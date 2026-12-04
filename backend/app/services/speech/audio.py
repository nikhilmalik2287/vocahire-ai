"""Acoustic features from a mono PCM WAV answer.

Measures only delivery mechanics (timing, loudness, recording quality). Nothing here
infers personality, confidence, honesty or ability, and accent plays no part.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass, field

import numpy as np

FRAME_S = 0.03
MIN_PAUSE_S = 0.45
MERGE_GAP_S = 0.25


class AudioError(ValueError):
    pass


@dataclass
class AudioFeatures:
    duration: float
    speech_duration: float
    pause_count: int
    total_pause: float
    longest_pause: float
    segments: list[tuple[float, float]]
    rms_dbfs: float | None
    clipping_ratio: float
    snr_db: float | None
    flags: list[str] = field(default_factory=list)


def decode_wav(data: bytes, max_seconds: int = 300) -> tuple[np.ndarray, int]:
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioError("Audio must be a WAV file")
    try:
        with wave.open(io.BytesIO(data)) as w:
            sr, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            if width != 2:
                raise AudioError("Audio must be 16-bit PCM")
            if not 8000 <= sr <= 48000:
                raise AudioError("Unsupported sample rate")
            if n / sr > max_seconds:
                raise AudioError(f"Answer audio longer than {max_seconds} seconds")
            raw = w.readframes(n)
    except wave.Error as e:
        raise AudioError(f"Invalid WAV: {e}") from e
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def analyze(x: np.ndarray, sr: int) -> AudioFeatures:
    duration = len(x) / sr
    flen = max(1, int(sr * FRAME_S))
    n = len(x) // flen
    if n < 3:
        return AudioFeatures(duration, 0.0, 0, 0.0, 0.0, [], None, 0.0, None, ["very_short"])
    frames = x[: n * flen].reshape(n, flen)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-12)
    noise = float(np.percentile(db, 10))
    peak = float(np.percentile(db, 95))
    threshold = max(noise + 0.35 * (peak - noise), noise + 6.0, -55.0)
    voiced = db > threshold

    # voiced runs -> segments, merging tiny gaps
    segs: list[list[float]] = []
    start = None
    for i, v in enumerate(voiced):
        if v and start is None:
            start = i
        if not v and start is not None:
            segs.append([start * FRAME_S, i * FRAME_S])
            start = None
    if start is not None:
        segs.append([start * FRAME_S, n * FRAME_S])
    merged: list[list[float]] = []
    for s in segs:
        if merged and s[0] - merged[-1][1] < MERGE_GAP_S:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    merged = [s for s in merged if s[1] - s[0] >= 0.12]

    gaps = [b[0] - a[1] for a, b in zip(merged, merged[1:], strict=False)]
    pauses = [g for g in gaps if g >= MIN_PAUSE_S]
    speech_dur = float(sum(e - s for s, e in merged))
    speech_db = db[voiced]
    rms_dbfs = float(20 * np.log10(np.sqrt(np.mean((10 ** (speech_db / 20)) ** 2)) + 1e-12)) if speech_db.size else None
    clipping = float(np.mean(np.abs(x) >= 0.985))
    snr = (rms_dbfs - noise) if rms_dbfs is not None else None

    flags = []
    if duration < 2.0:
        flags.append("very_short")
    if rms_dbfs is not None and rms_dbfs < -38:
        flags.append("low_volume")
    if clipping > 0.005:
        flags.append("clipping")
    if snr is not None and snr < 12:
        flags.append("background_noise")
    if not merged:
        flags.append("no_speech_detected")
    return AudioFeatures(
        duration=round(duration, 2), speech_duration=round(speech_dur, 2), pause_count=len(pauses),
        total_pause=round(float(sum(pauses)), 2), longest_pause=round(float(max(pauses, default=0.0)), 2),
        segments=[(round(a, 2), round(b, 2)) for a, b in merged],
        rms_dbfs=round(rms_dbfs, 1) if rms_dbfs is not None else None, clipping_ratio=round(clipping, 4),
        snr_db=round(snr, 1) if snr is not None else None, flags=flags,
    )
