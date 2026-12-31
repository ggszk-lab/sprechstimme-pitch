# Released results

Derived data released with the companion paper (journal article in
preparation). Everything here is *output* of the pipeline
described in [docs/method.md](../docs/method.md), computed on the
five-recording paper-1 corpus ([docs/data.md](../docs/data.md) §6);
the *input* metadata live in [`data/metadata/`](../data/metadata/).

Provenance: these files were exported from the (private) analysis
repository and are reproducible from the released code — the
per-note layer via `notebooks/02_paper_reproduction.ipynb`, the
sensitivity layer via the scripts in [`scripts/`](../scripts/)
(see below). License: CC BY 4.0, same as the metadata CSVs.

## Listening log

[`listening_log.md`](listening_log.md) — note-by-note record of the
aural checks reported in the companion paper: segment-window
verification per recording, the recorded verdicts on flagged and
kept-but-deviating notes, and the full reliability-filter flag
inventory with pointers into the per-note CSV.

## Separation-quality layer

### `flute_leakage_m10_m11.csv`

One row per recording: the separation-quality measurement reported in
the paper (Method, source separation). On the flute-only passage
mm. 10-11 (`seg_p07_m10_m11`), `rms_ratio_vocals_over_orig` is the
ratio of RMS amplitudes between the separated vocals stem and the
original mix — the residual flute leakage (0.5% for ath-1973 and
hul-2012 up to 7.2% for bou-1961). Exported from the (private)
analysis repository like the per-note layer.

### `flute_tuning_m10_m11.csv`

Rough tuning check on the same passage, original mix: circular mean of the
flute's deviation from the nearest A4 = 440 Hz semitone (`deviation_cent`,
within about 15 cents in every recording) and how closely the frames
cluster around it (`concentration`, 0 to 1). Written by
`scripts/check_flute_tuning.py` (needs audio under `data/audio/`).

## Per-note layer

### `note_errors_all_segments.csv`

One row per (recording, segment, source, note): the per-note pitch
estimates **with exclusion reasons**, i.e. the layer between raw pYIN
frames and the per-segment metrics.

| column | meaning |
|---|---|
| `recording_id`, `segment_id` | join keys to `data/metadata/segments.csv` |
| `source` | `demucs_vocals` (separated vocals stem, used in the paper) or `original` (unseparated mix, robustness comparison) |
| `bar_number`, `note_index` | join keys to `data/metadata/score_events.csv` |
| `ref_pitch_name`, `ref_pitch_cent` | notated pitch and its cent value (A4 = 440 Hz reference) |
| `voiced_ratio` | fraction of pYIN frames voiced within the note window |
| `f0_iqr_cent` | interquartile range of f0 within the note window, cents |
| `est_cent_median` | median estimated pitch of the note, cents |
| `error_cent`, `abs_error_cent` | signed / absolute deviation from `ref_pitch_cent` |
| `pitch_class_error` | `within` or an octave/fifth label (`oct_1`, `oct_2`, `fifth_down`, `fifth_up`, …) |
| `is_pyin_unreliable` | reliability-filter verdict (voiced < 0.5 OR IQR > 500c OR octave error; the fifth labels are diagnostic only) |
| `unreliable_reasons` | which criteria fired (empty when reliable) |

With the paper's baseline filter, 10 of 120 notes (demucs_vocals,
5 recordings x 24 notes) are flagged unreliable; on the unseparated
`original` source the count rises to 18.

Release v1.0 and the JSMPC 2026 proceedings paper also excluded notes
labelled `fifth_down` / `fifth_up` (15 and 24 notes). Only the bou-1961
values differ as a result; see [docs/method.md](../docs/method.md) §4.

## Per-segment / per-recording layer

### `segment_metrics.csv`

One row per (recording, segment): the three axes at full precision.
Key columns: `performer_offset_cent` (register), `range_compression`
(range), `contour_correlation` (contour, score-informed Spearman rho),
plus `n_notes` / `n_kept` (notes surviving the reliability filter) and
supporting statistics. This file is the input to
`scripts/sensitivity_e1.py`.

### `classification_summary.csv`

One row per recording: aggregated axes (`offset_med_cent`, `range_med`,
`contour_med`, `contour_std`), the resulting `classified_type`
(pitch-faithful / directed-recitation / variable-contour), and the
`classification_basis` string spelling out which thresholds decided it.

`pitch-faithful` means faithful to the notated pitches at the level of
note medians; it says nothing about rhythm, dynamics, timbre, or how each
pitch is left. The same type was called `score-faithful` in release v1.0
and in the JSMPC 2026 proceedings paper. Likewise `variable-contour` was
called `dynamic` there. The rule and all assignments are unchanged.

## PCA layer (`pca/`)

An auxiliary PCA over the four normalized deviation quantities (the three
axes plus sigma_contour), n=5. It was reported in the JSMPC 2026
proceedings paper; the journal manuscript no longer uses it, because with
five recordings it says little about how the axes relate. It is kept here
for readers of the proceedings, whose own values are those of release v1.0
(before the change to the reliability filter described above).
Regenerate with:

```bash
python scripts/export_pca.py  # needs numpy + scikit-learn (installed via uv sync)
```

| file | content |
|---|---|
| `pca/pca_explained_variance.csv` | eigenvalue, variance ratio, cumulative per PC (PC1 73.6%, PC2 22.7%) |
| `pca/pca_loadings.csv` | raw component vectors and the sqrt(eigenvalue)-scaled loadings drawn as biplot arrows |
| `pca/pca_scores.csv` | PC1/PC2 coordinates of the five recordings |

## Sensitivity layer (`sensitivity/`)

Robustness checks reported in the companion paper (Section on
sensitivity analysis and the appendix). Regenerate with:

```bash
python scripts/sensitivity_e1.py                  # stdlib only
python scripts/sensitivity_filter_grid.py         # needs scipy (installed via uv sync)
python scripts/sensitivity_contour_convention.py  # stdlib only
python scripts/sensitivity_data_variants.py       # needs scipy + pandas (installed via uv sync)
python scripts/sensitivity_pyin_perturbation.py   # needs audio under data/audio/
```

| file | produced by | content |
|---|---|---|
| `loso_reclassification.csv` | `sensitivity_e1.py` | leave-one-segment-out reclassification (20 cases; all stable) |
| `threshold_grid.csv` | `sensitivity_e1.py` | classification thresholds grid, sigma x offset 3x3 (9/9 match baseline) |
| `stability_summary.csv` | `sensitivity_e1.py` | combined stability rate, 45 perturbations per recording (all 1.00) |
| `boundary_margin.csv` | `sensitivity_e1.py` | headroom of each recording to the decision boundaries |
| `E1_sensitivity_summary.md` | `sensitivity_e1.py` | human-readable summary of the above |
| `filter_grid_types.csv` | `sensitivity_filter_grid.py` | reliability-filter thresholds grid, voiced x IQR 3x3 (all cells reproduce the baseline types) |
| `sign_agreement.csv` | `sensitivity_filter_grid.py` | per-segment direction agreement of kept adjacent intervals (complement to rank-based contour) |
| `pyin_unreliability_sensitivity.csv` | exported from the private analysis repository | flagged-note counts over the same voiced x IQR 3x3 filter grid (n_flagged 8-20 of 120; the paper's "8 to 20" figure) plus MAE summaries |
| `contour_convention.csv` | `sensitivity_contour_convention.py` | per-segment contour rho under the published bridging convention vs. a strict-adjacency convention (no interval across a filtered-out note) |
| `contour_convention_summary.csv` | `sensitivity_contour_convention.py` | per-recording sigma_contour and classification under both conventions (all five types stable; the strict convention drops the aurally verified her-1991 inversion segment to a single interval) |
| `data_variants.csv` | `sensitivity_data_variants.py` | axes, sigma_contour and type under other note selections: without the IQR criterion, without any filter, only the 16 notes kept in all five recordings, without the G♯4 of her-1991 m19, and on the unseparated originals. Types change only without any filter (hul-2012) and without separation (bou-1961, bou-1977) |
| `range_pooled.csv` | `sensitivity_data_variants.py` | range over all kept notes of a recording taken together, which unlike the median of the segment ranges includes the distances between segments; also with each segment left out |
| `contour_attainable.csv` | `sensitivity_data_variants.py` | highest contour value reachable in each segment with all notes kept, given the repeated intervals of the score |
| `pyin_perturbation_grid.csv` | `sensitivity_pyin_perturbation.py` | classification under a frame x hop 3x3 pYIN grid plus onset shifts (+-20/50 ms) and per-note jitter (+-30 ms, 3 seeds): 16 configs x 5 recordings, all types stable (needs user-supplied audio) |
| `pyin_perturbation_segments.csv` | `sensitivity_pyin_perturbation.py` | per-segment three-axis values for every perturbation configuration |
