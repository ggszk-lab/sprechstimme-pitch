#!/usr/bin/env python3
"""Rough tuning check: the flute of mm. 10-11 against the A4 = 440 Hz grid.

Runs pYIN on the flute-only passage of the original mix and takes the
circular mean of the F0 deviations from the nearest equal-tempered
semitone. This is a rough estimate (vibrato, glides and note transitions are
not removed); it only serves to show that a recording's tuning cannot explain
register offsets of hundreds of cents.

Audio is NOT distributed with this repository: place the original recordings
under ``data/audio/<recording_id>/`` or as ``data/audio/<recording_id>*``.
Recordings whose audio cannot be found are skipped with a notice; the CSV is
written only when all five are present.

Input:  data/metadata/segments.csv, data/audio/... (user-supplied)
Output: results/flute_tuning_m10_m11.csv
Run: python scripts/check_flute_tuning.py
"""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AUDIO_DIR = ROOT / "data/audio"
OUT = ROOT / "results/flute_tuning_m10_m11.csv"
RECORDINGS = ["ath-1973", "hul-2012", "bou-1961", "bou-1977", "her-1991"]
AUDIO_EXTS = {".wav", ".flac", ".mp3", ".m4a", ".ogg", ".aiff", ".aif"}
SR = 22050


def find_original(rec: str) -> Path | None:
    files = [*sorted((AUDIO_DIR / rec).glob("*")), *sorted(AUDIO_DIR.glob(f"{rec}*"))]
    return next((p for p in files if p.is_file() and p.suffix.lower() in AUDIO_EXTS), None)


def main() -> None:
    seg = pd.read_csv(ROOT / "data/metadata/segments.csv")
    seg = seg[seg["segment_id"] == "seg_p07_m10_m11"].set_index("recording_id")
    rows = []
    for rec in RECORDINGS:
        path = find_original(rec)
        if path is None:
            print(f"[skip] {rec}: no original audio under data/audio/")
            continue
        start, end = float(seg.loc[rec, "start_s"]), float(seg.loc[rec, "end_s"])
        y, _ = librosa.load(path, sr=SR, offset=start, duration=end - start)
        f0, voiced, _ = librosa.pyin(
            y, fmin=librosa.note_to_hz("C4"), fmax=librosa.note_to_hz("C7"),
            sr=SR, frame_length=2048, hop_length=256,
        )
        cents = 1200 * np.log2(f0[voiced] / 440.0)
        z = np.exp(2j * np.pi * cents / 100).mean()
        rows.append({
            "recording_id": rec,
            "deviation_cent": round(float(np.angle(z)) / (2 * np.pi) * 100, 1),
            "concentration": round(float(abs(z)), 2),
            "n_voiced_frames": int(voiced.sum()),
        })
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    if len(df) == len(RECORDINGS):
        df.to_csv(OUT, index=False)
        print(f"Saved: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
