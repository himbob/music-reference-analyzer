# Report schema — version 1

`report.json` uses UTF-8 strict JSON. All missing/nonfinite numeric results become `null`. Object fields may be extended in future versions. The schema version, app version and engine source/dependency fingerprint accompany every run.

## Top-level keys

| Key | Meaning |
| --- | --- |
| `schema_version`, `app_version`, `engine` | Compatibility metadata. |
| `created_utc`, `project`, `settings` | Run provenance, resolved input manifest and options. |
| `target`, `reference` | Whole-song side results. |
| `comparison` | Matched full-mix and stem scalar comparisons, relative balance deltas, overlap deltas, unmatched roles, listening prompts. |
| `sections` | Named sections, each containing target/reference/comparison in the same shape. |
| `history` | Prior-target comparison or null. |
| `warnings`, `cache` | Caveats, backend errors, cache hit/miss counts. |

## Side results

`mix` and `stems[role]` each contain `source` (path, content SHA-256, region, cache hit) and `metrics`:

- `basic`: original digital meters and virtual gain.
- `stereo`: global stereo/mono quantities.
- `dynamics`: rolling ranges, activity, maximum RMS region, local summary and half-second timeline.
- `spectral`: native-supported upper frequency, `full`, `max_rms_passage`, `band_frame_power`, `frame_seconds`.
- `auditory`, `delay_candidates`, `vocal_space`: Complete/Deep only, with vocal metrics on vocal roles.
- `psychoacoustic`: Deep only; status, calibration, sampled windows, errors, summary.

Side-level `balance` stores original RMS/LUFS offsets for every stem. `overlap` stores status and pairwise aligned coactivity/overlap plus skipped roles. The band-frame order follows `audio.BANDS`. No raw audio samples are serialized.

## Comparisons

Each `comparison.mix` and `comparison.stems[role]` contains `metrics`: rows with `metric` (dotted metric path), `target`, `reference`, and `delta`. A delta is null when either value is missing or the metric is not comparable. Some incompatible spectral fraction paths are omitted entirely. Arrays and flags are stored only in the per-file metrics. `comparison.balance_delta` maps roles to relative offset deltas. `comparison.overlap_delta` compares same-role pair statistics across the two songs. `observations` are heuristic prompts with scope, metric path, delta, priority and message.

`metrics.csv` uses columns `section,scope,metric,target,reference,delta`. It exports paired scalar metric paths, not every side-level field or array; use JSON for balance, overlap, provenance and timeline data. CSV blanks represent missing values. A historical report with an incompatible fingerprint or loudness target is rejected.

## Manifest example

See `examples/project.example.json`. Relative paths resolve against the manifest's parent; GUI-entered relative paths resolve against the application working directory. Project reports save absolute paths for convenience. Set `aligned` only after verifying both start and end positions; `separated` denotes estimated stems. Sections use seconds `[start,end]` for each side.
