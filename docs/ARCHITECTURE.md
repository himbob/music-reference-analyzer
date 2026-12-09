# Architecture

## Goals and non-goals

One reproducible analysis engine, two interfaces, no hard-coded song paths, strict missing-value semantics, cache invalidation, and preservation of legacy algorithms for auditing. A plugin, native signed macOS bundle, real-time analyzer, AI source separation and automatic audio modification are outside this release.

## Package boundaries

```text
app.py (Streamlit)             mixref.cli (CLI)
        \                       /
          model.Project / Settings
                       |
                   project.run
                       |
                 engine.Analyzer ── content-addressed JSON cache
                       |
                   audio.load
                       |
          ┌────────────┼───────────────┐
      dynamics       spectral      auditory / spatial / deep
          └────────────┼───────────────┘
                  compare (pair metrics, overlap, balance)
                       |
                  report (HTML / JSON / CSV / MD)
```

| Module | Responsibility |
| --- | --- |
| `model.py` | Validated manifest, section selections, analysis settings. |
| `audio.py` | Native audio read, digital level and resampling primitives. |
| `engine.py` | Per-file pipeline, version/content fingerprint, strict JSON and atomic cache writes. |
| `dynamics.py` | Rolling RMS and local/global stereo measurements. |
| `spectral.py` | Common Welch band grid, channel power, time-frequency frame powers and width. |
| `auditory.py` | Batched ERB and transient descriptors and modulation proxies. |
| `spatial.py` | Envelope-delay clues and vocal phrase tail estimation. |
| `deep.py` | Lazy optional model dependency, per-window failures. |
| `compare.py` | Scalar A/B deltas, original-gain stem balance, time-frequency overlap, evidence-based audition prompts. |
| `project.py` | Sequential target/reference, explicit sections, history. |
| `report.py` | Portable artifacts; no external web assets. |

## Measurement contract

Native digital gain is never overwritten. BS.1770-style integrated loudness is measured on native mono/stereo channels. A separate virtual gain `G = requested LUFS − measured LUFS` is added to spectral power in dB and to RMS curves. Raw RMS/peak/stem offsets remain unchanged. Each stem also receives its own virtual match for tone comparisons. Neither matched gain nor deep calibration is used for original-level balance.

A common 48 kHz resampling grid is used for spectral and auditory analysis. Native Nyquist limits are retained and out-of-range bands are null. Spectra use mid and side power sum, mathematically equivalent to mean channel energy, so anti-phase signals do not disappear. The auditory mid descriptor is intentionally distinct from the full channel spectrum.

## Resource management

Files are processed sequentially, one decoded audio file/region at a time. Spectral processing uses 0.5 s blocks, auditory FFTs use 256-frame batches, and true peak uses overlapped chunks. Long file arrays still require RAM; loudness calculations and resampling are not fully streaming. Deep metrics are sampled and optional. Numerical library threads are bounded with threadpoolctl, while the launcher uses Unix nice. These controls are not a hard CPU or memory cap. Reference hashes require disk reads on every lookup.

## Cache and reproducibility

Cache key: SHA-256 of source audio bytes, region, vocal flag, complete settings, app/schema versions, dependency versions and source-code hash. The file's size, modification time and inode are checked before/after measurement. Results with incomplete optional deep backends are not cached. Cache writes use atomic replacement. Results contain no decoded audio. Changing an algorithm, dependency version or input invalidates cache by design. Avoid editing a bounce during analysis.

## Design decisions

- Streamlit rather than a native UI: fastest way to support local filesystem paths with a shared Python engine. The browser interface is not a separate audio engine.
- JSON manifest rather than guessing stems: role mismatch and incorrect alignment are worse than an extra setup step.
- No arbitrary quality score: distances from a reference are descriptive, not universally good/bad.
- No automatic EQ suggestions in dB: reported band power differences are not transfer-function estimates.
- Preserve legacy originals unchanged under `legacy/`; do not import their hard-coded CLI workflows.

## References

- Streamlit run/configuration: https://docs.streamlit.io/develop/concepts/architecture/run-your-app and https://docs.streamlit.io/develop/api-reference/configuration/config.toml
- pyloudnorm: https://github.com/csteinmetz1/pyloudnorm
- MoSQITo metric scope: https://mosqito.readthedocs.io/en/latest/source/user_guide/scope.html
