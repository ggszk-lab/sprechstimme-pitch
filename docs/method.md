# Method

This document describes the analysis pipeline used by `sprechstimme_pitch`,
the rationale for each design choice, and pointers to the implementation.

For a high-level introduction see [README.md](../README.md);
for the dataset itself see [data.md](data.md).

## 1. Pipeline overview

```
Score (MusicXML)                        Recording (.wav / .mp3 / .flac)
   |                                       |
   |  manual transcription / OMR           |  manual segment annotation
   v                                       v
score_events.csv                       segments.csv
   |                                       |
   |       segment_score_map.csv           |
   |       (per-note time windows)         |
   +------------------+--------------------+
                      |
                      v
            sprechstimme_pitch.alignment.recompute_times
            (duration-weighted division of segment time)
                      |
                      v
            sprechstimme_pitch.pitch.track_pitch
            (librosa.pyin -> per-frame f0_hz, voiced_flag)
                      |
                      v
            per-note diagnostics
              note_voiced_ratio, note_f0_iqr_cent
              classify_pitch_class_error, is_pyin_unreliable
                      |
                      v
            sprechstimme_pitch.metrics.compute_three_axis_metrics
              register_offset_cent, range_compression, contour_correlation
                      |
                      v
            aggregate_metrics      ->     classify_performance
            (per-recording)               (pitch-faithful / directed-recitation / variable-contour)
                      |
                      v
            sprechstimme_pitch.plotting.*
            (radar / decision flow)
```

`notebooks/01_quickstart.ipynb` walks through this pipeline end-to-end
on one segment.

## 2. Three-axis decomposition

The deviation between a performer's pitch and the score is decomposed
into three axes, each of which captures a different
musical dimension of the speech-song spectrum.

### register (offset)

Overall pitch shift relative to the score, in cents.

```
register_offset_cent = median(est - score)   # over reliable notes
```

Interpretation: how much higher or lower the performer is, taken as a
whole. A speech-leaning performer often centers far above or below the
notated tessitura.

### range (compression)

Ratio of the pitch span actually used by the performer to the span
notated in the score.

```
range_compression = std(est) / std(score)    # population std, ddof=0
```

Values:

- ≈ 1.0 — the performer uses the same pitch range as the score
- < 1.0 — flattening / monotone delivery
- > 1.0 — exaggerated melodic contour

The implementation requires at least `min_notes` reliable notes
(default `3`) and a non-zero score variance; otherwise it returns NaN.

### contour (shape)

Adherence to the score's pitch shape.

```
contour_correlation = spearmanr(diff(est), diff(score))   # adjacent intervals
```

Values:

- ≈ 1.0 — the intervals are ranked as in the score (large rises, small
  moves and large falls come where the score has them)
- ≈ 0 — no rank relation to the score's intervals
- ≈ -1.0 — ranked opposite to the score

We use `np.diff` (adjacent pitch differences) rather than the raw
sequence so the metric is invariant to register and range — those
dimensions are captured by the other two axes.

The value rests on few intervals (3 to 6 per segment). When the score
repeats an interval and the performance has no ties, 1.0 cannot be reached:
with all notes kept the highest attainable value is 1.00 in m5, 0.94 in m8,
0.87 in m13 and 0.97 in m18.6--m19.5, and m13 (three intervals) can only take
-0.87, 0 or 0.87. See `results/sensitivity/contour_attainable.csv`.

A zero-variance guard returns NaN when either side has no interval
variation (for example, all-equal score intervals on which Spearman is
undefined).

### Per-recording aggregation

For type classification we aggregate the per-segment metrics across all
voice segments of one recording:

- `register_offset_cent`        — median across segments
- `range_compression`           — median across segments
- `contour_correlation_median`  — median across segments
- `contour_correlation_std`     — std across segments (decides the variable-contour type)

`metrics.aggregate_metrics` performs this rollup; missing per-segment
values are skipped via nanmedian / nanstd.

## 3. Performance type classification

A recording is classified into one of three types using a deterministic
decision flow (see `metrics.classify_performance`):

```
contour_std > 0.3 ?                 -> variable-contour
otherwise, |offset| > 400 cents ?   -> directed-recitation
otherwise                            -> pitch-faithful
```

Both thresholds are tuneable function arguments
(`contour_std_threshold`, `offset_abs_threshold_cent`). The defaults are
calibrated against the five-recording paper-1 corpus and may need to be
revisited when extending the analysis to additional recordings.

The decision order matters: a recording with both a large register
offset and high contour variability is labeled `variable-contour` rather than
`directed-recitation`, because a median offset and contour describe a
recording poorly when its segments differ strongly from one another.

The `variable-contour` type was called `dynamic` in release v1.0 and in the
JSMPC 2026 proceedings paper. The rule and all assignments are unchanged;
the new name says what is measured (contour that varies between segments)
and avoids confusion with loudness.

## 4. pYIN reliability filtering (issue #12 spec)

Pitch tracking with pYIN is reliable for sustained voiced tones but
not for whispered, breathy, or rapidly modulated notes that are common
in Sprechstimme. We filter unreliable notes *before* computing the
three-axis metrics, with the explicit goal of keeping the performer's
musical deviation while removing the tracker's locking errors.

A note is flagged as unreliable when **any** of these hold:

| Condition           | Default threshold | Reason tag             |
|---------------------|-------------------|------------------------|
| `voiced_ratio < t`  | `t = 0.5`         | `voiced_low`           |
| `f0_iqr_cent > t`   | `t = 500`         | `iqr_high`             |
| octave error        | `tol = 50` cent   | `pitch_class_<oct_1\|oct_2>` |
| `voiced_ratio` NaN  | —                 | `no_estimate`          |

The pitch-class error labels a per-note error by its size:

- `oct_1`      — `|err| ≈ 1200 ± tol` (octave error)
- `oct_2`      — `|err| ≈ 2400 ± tol` (two-octave error)
- `fifth_down` — `err ≈ -700 ± tol`   (diagnostic label only)
- `fifth_up`   — `err ≈ +700 ± tol`   (diagnostic label only)
- `within`     — none of the above

Only the octave labels exclude a note. A fifth (3:2) is not a
sub-multiple of the true F0, and an error of that size can be a genuine
low pitch: the five bou-1961 notes near -700 cents were audibly low when
checked by ear. Release v1.0 and the JSMPC 2026 proceedings paper also
excluded the fifth labels; the change moves only bou-1961 (range 0.83 ->
0.96, contour 0.87 -> 0.80, contour std 0.07 -> 0.12) and leaves every
offset and type unchanged.

Crucially we do **not** filter notes solely by absolute error magnitude.
A 770-cent deviation that does not match an octave is interpreted
as the performer's intentional speech-like delivery and kept for the
three-axis computation.

`is_pyin_unreliable` returns `(flag, reasons)` where `reasons` is a
comma-separated string drawn from the tags above; the empty string
means reliable. This makes per-corpus filter audits cheap.

The voiced-ratio and IQR criteria mark notes *without one stable pitch*.
That can be a tracking failure, but also a genuine wide glide of the kind
Schoenberg's foreword describes, so these criteria remove some real
Sprechstimme: by ear, three of the eight notes flagged by IQR are glides and
five could not be decided (see the listening log). Dropping the IQR criterion leaves all five types unchanged;
dropping the whole filter turns hul-2012 into `variable-contour` through its
one octave error (`results/sensitivity/data_variants.csv`).

The results also depend on source separation: on the unseparated originals
both Boulez recordings become `variable-contour`, because their contour
values turn erratic where the flute sounds with the voice.

## 5. Segment-to-score alignment

`segment_score_map.csv` lists, for each `(recording_id, segment_id)`
pair, the score events covered by that segment in performance order.
Two alignment strategies are available, depending on how strongly the
performer's note durations deviate from the score.

### 5.1 Duration-weighted division — `alignment.recompute_times`

The wall-clock time stamps for each note are derived from a simple
duration-weighted division of the segment's total span:

```
note_span_s = segment_span_s * (note.duration_qn / sum(duration_qn))
```

This is the default strategy used by the paper-1 corpus
(`ath-1973`, `hul-2012`, `bou-1961`, `bou-1977`, `her-1991`). It is
intentionally lightweight and works well when the performer's relative
note durations stay close to the score's notated values.

The fields `start_s` / `end_s` for the *segment* are annotated by hand
in `segments.csv`: initial positions came from matching the pitch track to
the score (`ath-1973`, `hul-2012`) or from scaling the `ath-1973` positions
to the length of the other recordings, and every start and end was then
checked by ear and adjusted where necessary. No single note window was
moved. The per-note `start_s` / `end_s` in
`segment_score_map.csv` are then computed from those segment boundaries
plus the score's `duration_qn`.

### 5.2 f0 × score DP auto-alignment — `alignment.auto_align_dtw`

Speech-extreme Sprechstimme delivery can break the proportional
assumption. The Stiedry-Wagner 1940 demo recording is an extreme case:
its first note of m5 lasts roughly 2.5× longer than the proportional
split would assign, so the rest of the segment's windows shift by
about one note and end up measuring the wrong pitch.

`auto_align_dtw` solves this by consuming the per-frame f0 trace
together with the score and computing the *optimal monotonic
segmentation* of frames onto notes by 1-D dynamic programming. The
per-frame cost is

```
cost(m, j) = min(|obs_cent[j] - notated_cent[m]|, max_cost_cent)   # if reliable
           = neutral_cost_cent                                      # otherwise
```

plus a quadratic per-note duration prior

```
prior(m) = lambda_dur * (L_m - E_m)^2 / E_m
```

where `E_m` is the expected note length in frames derived from
`notated_dur_qn` and `L_m` is the assigned length. The prior keeps
assignments near the score's notated durations while still allowing
rubato. Defaults (`max_cost_cent=1200`, `neutral_cost_cent=300`,
`lambda_dur=500`) are calibrated on the Stiedry-Wagner 1940 demo.

The per-note `start_s` / `end_s` rows for `sch-1940-sti` in
`segment_score_map.csv` are the result of this DP alignment
(`notes` column = `auto-aligned (f0×score DP, 2026-05-25)`); no
manual correction is applied. The intent is to demonstrate the
pipeline on a non-curated speech-extreme recording, accepting that
some boundaries will be off by hundreds of milliseconds where the
pYIN trace is too sparse to anchor them.

Callers must compute `obs_cent` and `obs_reliable` from the
segment's pYIN output themselves (the function is audio-dependent
but stays pure-numpy). See the alignment docstring and
`tests/test_alignment.py` for examples.

## 6. Implementation map

| Pipeline step        | Module                              | Public entry point                    |
|----------------------|-------------------------------------|---------------------------------------|
| Pitch tracking       | `sprechstimme_pitch.pitch`          | `track_pitch`                         |
| Per-note diagnostics | `sprechstimme_pitch.pitch`          | `note_voiced_ratio`, `note_f0_iqr_cent` |
| Reliability flag     | `sprechstimme_pitch.pitch`          | `classify_pitch_class_error`, `is_pyin_unreliable` |
| Time alignment       | `sprechstimme_pitch.alignment`      | `recompute_times`, `auto_align_dtw`   |
| Three-axis metrics   | `sprechstimme_pitch.metrics`        | `compute_three_axis_metrics`          |
| Aggregation          | `sprechstimme_pitch.metrics`        | `aggregate_metrics`                   |
| Classification       | `sprechstimme_pitch.metrics`        | `classify_performance`                |
| Visualization        | `sprechstimme_pitch.plotting`       | `plot_radar_chart`, `plot_type_classification_flow` (`plot_pca_biplot`: JSMPC 2026 only) |

All names are also re-exported at the package top level
(`from sprechstimme_pitch import classify_performance` etc.).

## 7. Reproducibility scope

This repository reproduces the *measurement and classification* layer
of paper 1. Specifically:

- Given identical input audio, identical metadata CSVs, and the same
  pYIN parameters, the per-note pitch estimates are deterministic up to
  floating-point arithmetic.
- The reliability filter, three-axis metrics, aggregation, and type
  classification are pure functions and bit-reproducible across machines.

What this repository **does not** reproduce:

- The original audio recording itself (commercial recordings cannot be
  redistributed; see [LEGAL_NOTICE.md](../LEGAL_NOTICE.md)).
- Manual annotation of segment boundaries (the result is shipped as
  `segments.csv`, but the upstream listening / decision process is not
  in scope).
- Score transcription from the printed parts (shipped as
  `score_events.csv`).

## 8. Known limitations

- **Five-recording corpus**: the type-classification thresholds and
  visualization color/marker maps in `plotting.py` are tuned for the
  paper-1 corpus. Add new recordings carefully and revisit thresholds.
- **Single-piece pipeline**: `piece_id` columns exist in every CSV and
  the code does not hard-code the value, but in practice only
  *Pierrot lunaire* No. 7 is covered. Other movements would need their
  own `score_events.csv` and `segments.csv`.
- **Coarse time alignment**: the default `recompute_times` is pure
  duration-weighted division and breaks down for heavily rubato
  passages. `auto_align_dtw` is a partial remedy that consumes the f0
  trace; it is used for `sch-1940-sti` and recommended for any
  speech-extreme delivery. Neither method performs true metrical
  alignment.
- **No portamento detection**: continuity / portamento metrics are
  outside paper 1's scope and are deferred to paper 2.
