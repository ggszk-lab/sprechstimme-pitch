#!/usr/bin/env python3
"""Sensitivity of the axes and types to which notes enter the analysis.

Recomputes the per-recording values from the released per-note estimates
under alternative note selections:

  baseline            Demucs vocals, full reliability filter (published values)
  no_iqr_criterion    voiced-ratio and octave criteria only
  no_filter           every note that has an estimate
  common_notes        only notes kept in all five recordings
  without_her_m19.6   baseline minus the G#4 of her-1991 m19
  unseparated         original mix instead of the vocals stem, own filter flags

It also writes the range over all kept notes of a recording taken together
(as opposed to the median of the per-segment ranges), and the values the
contour coefficient can reach in each segment given the repeated intervals
of the score.

Input:  results/note_errors_all_segments.csv
        results/segment_metrics.csv          (sanity gate)
        results/classification_summary.csv   (sanity gate)
Output: results/sensitivity/
  - data_variants.csv       ... variant x recording: axes, sigma_contour, type
  - range_pooled.csv        ... range over all kept notes, and without each segment
  - contour_attainable.csv  ... per segment: intervals and highest attainable rho

Sanity gate: the baseline must reproduce the published segment values and types.

Dependencies: numpy, scipy, pandas and the sprechstimme_pitch package.
Run: python scripts/sensitivity_data_variants.py
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sprechstimme_pitch.metrics import classify_performance  # noqa: E402

RESULTS = ROOT / "results"
OUT = RESULTS / "sensitivity"

RECORDINGS = ["ath-1973", "hul-2012", "bou-1961", "bou-1977", "her-1991"]
SEGMENTS = ["seg_p07_m5", "seg_p07_m8", "seg_p07_m13", "seg_p07_m18b6_m19b5"]
MIN_NOTES = 3
NOTE_KEY = ["segment_id", "bar_number", "note_index"]


def segment_axes(g: pd.DataFrame) -> tuple[float, float, float]:
    """Offset, range, contour; NaN below MIN_NOTES kept notes, as in the package."""
    if len(g) < MIN_NOTES:
        return (np.nan,) * 3
    est, ref = g["est_cent_median"].to_numpy(), g["ref_pitch_cent"].to_numpy()
    rho = spearmanr(np.diff(est), np.diff(ref)).statistic
    return float(np.median(est - ref)), float(est.std() / ref.std()), float(rho)


def recording_row(variant: str, rec: str, notes: pd.DataFrame) -> dict:
    axes = {s: segment_axes(notes[notes["segment_id"] == s]) for s in SEGMENTS}
    offset, rng, _ = np.nanmedian(list(axes.values()), axis=0)
    rhos = [a[2] for a in axes.values()]
    sigma = float(np.nanstd(rhos))
    row = {
        "variant": variant,
        "recording_id": rec,
        "n_notes": len(notes),
        "offset_med_cent": round(float(offset), 1),
        "range_med": round(float(rng), 3),
        "contour_med": round(float(np.nanmedian(rhos)), 3),
        "contour_std": round(sigma, 3),
        "type": classify_performance(float(offset), sigma),
    }
    for s, rho in zip(SEGMENTS, rhos):
        row[f"contour_{s.removeprefix('seg_p07_')}"] = round(rho, 3)
    return row


def write(df: pd.DataFrame, name: str) -> None:
    df.to_csv(OUT / name, index=False)
    print(f"\n{name}\n{df.to_string(index=False)}")


def main() -> None:
    notes = pd.read_csv(RESULTS / "note_errors_all_segments.csv")
    notes["unreliable_reasons"] = notes["unreliable_reasons"].fillna("")
    notes = notes.sort_values(["recording_id", *NOTE_KEY], kind="stable")
    has_estimate = notes["est_cent_median"].notna()
    stem, mix = notes["source"] == "demucs_vocals", notes["source"] == "original"
    kept = ~notes["is_pyin_unreliable"] & has_estimate
    base = notes[stem & kept]

    n_recordings_kept = base.groupby(NOTE_KEY)["recording_id"].transform("nunique")
    her_m19_6 = (
        (base["recording_id"] == "her-1991")
        & (base["bar_number"] == 19)
        & (base["note_index"] == 6)
    )
    not_iqr = ~notes["unreliable_reasons"].str.contains("voiced_low|no_estimate|oct_")
    variants = {
        "baseline": base,
        "no_iqr_criterion": notes[stem & has_estimate & not_iqr],
        "no_filter": notes[stem & has_estimate],
        "common_notes": base[n_recordings_kept == len(RECORDINGS)],
        "without_her_m19.6": base[~her_m19_6],
        "unseparated": notes[mix & kept],
    }

    # --- sanity gate: published segment values and types ---
    published = pd.read_csv(RESULTS / "segment_metrics.csv").set_index(
        ["recording_id", "segment_id"]
    )
    for (rec, seg), g in base.groupby(["recording_id", "segment_id"]):
        ref = published.loc[(rec, seg)]
        want = ref[["performer_offset_cent", "range_compression", "contour_correlation"]]
        if not np.allclose(segment_axes(g), want.astype(float), atol=1e-6):
            sys.exit(f"sanity gate failed: {rec} {seg}")
    types = pd.read_csv(RESULTS / "classification_summary.csv").set_index("recording_id")

    rows = [
        recording_row(v, rec, df[df["recording_id"] == rec])
        for v, df in variants.items()
        for rec in RECORDINGS
    ]
    for r in rows:
        r["same_as_published"] = r["type"] == types.loc[r["recording_id"], "classified_type"]
        if r["variant"] == "baseline" and not r["same_as_published"]:
            sys.exit(f"sanity gate failed: type of {r['recording_id']}")
    OUT.mkdir(parents=True, exist_ok=True)
    write(pd.DataFrame(rows), "data_variants.csv")

    # --- range over all kept notes of a recording ---
    rows = []
    for rec in RECORDINGS:
        g = base[base["recording_id"] == rec]
        row = {"recording_id": rec, "n_notes": len(g)}
        for left_out in [None, *SEGMENTS]:
            h = g[g["segment_id"] != left_out]
            name = f"without_{left_out.removeprefix('seg_p07_')}" if left_out else "range_pooled"
            row[name] = round(
                float(h["est_cent_median"].std(ddof=0) / h["ref_pitch_cent"].std(ddof=0)), 3
            )
        rows.append(row)
    write(pd.DataFrame(rows), "range_pooled.csv")

    # --- attainable contour values, all notes kept, no ties in the performance ---
    score = notes[stem & (notes["recording_id"] == RECORDINGS[0])]
    rows = []
    for seg in SEGMENTS:
        steps = np.diff(score.loc[score["segment_id"] == seg, "ref_pitch_cent"])
        values = sorted(
            {round(float(spearmanr(steps, p).statistic), 3)
             for p in itertools.permutations(range(len(steps)))}
        )
        rows.append({
            "segment_id": seg,
            "n_intervals": len(steps),
            "score_intervals_cent": " ".join(f"{s:+.0f}" for s in steps),
            "max_contour": values[-1],
            "n_distinct_values": len(values),
        })
    write(pd.DataFrame(rows), "contour_attainable.csv")


if __name__ == "__main__":
    main()
