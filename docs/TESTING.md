# Testing and validation

## Status for v0.1.0

The core engine was executed in a Linux Python environment with NumPy 2.3.5, SciPy 1.17.0, SoundFile 0.13.1 and pyloudnorm 0.2.0. Nine synthetic automated tests passed. A separate end-to-end CLI demo generated two mixes, six stems and one matched section and wrote the HTML, JSON, CSV and Markdown reports successfully. Repeating the CLI run verified full cache reuse.

| Area | Status |
| --- | --- |
| Core file analysis, native loudness, matched power and mono compatibility | Tested with synthetic signals |
| Mono and stereo, low sample rate, short and silent files | Tested |
| Complete auditory texture and vocal activity/tails | Tested for structural outputs and known invariants, not calibrated accuracy |
| Cache hits and invalidation after audio/settings change | Tested |
| Matched stems, overlap, explicit sections, history and report generation | Tested |
| CLI end-to-end demo | Tested |
| Streamlit UI | Source compiled; dependency unavailable in build environment, so runtime UI not tested |
| MoSQITo Deep mode | Missing-backend behavior tested; actual model output not tested (dependency unavailable) |
| macOS installation, performance and browser playback | Not tested in build environment |
| Full-length commercial/reference audio and legacy numerical parity | Not tested; no actual music provided in this build turn |

## Run tests locally

```bash
./install.command
# Subsequent runs:
.venv/bin/python -m pytest -q
```

The tests generate temporary floating-point WAVs and delete them with pytest's temporary directory lifecycle. They do not touch your DAW sessions.

## Test coverage

1. Known sine amplitude, crest factor and +6.02 dB gain change; loudness-matched band energy remains invariant.
2. Anti-phase stereo: correlation -1, severe mono fold loss, but retained channel-domain bass energy.
3. Low-sample-rate mono, short duration, silence, unsupported bands, and strict JSON.
4. Interpolated peak cannot be lower than sample peak.
5. Complete mode's ERB distribution sums to one; vocal phrase activity and loudness metrics are present.
6. Cache reuse and invalidation for changed input content or settings.
7. End-to-end comparison, aligned disjoint-frequency stems, section analysis, escaped HTML, CSV, cached prior-version comparison.
8. Unconfirmed alignment, unmatched role behavior, and duplicate-role validation.
9. Deep mode explicitly indicates unavailable metrics on a short input without the optional backend.

## Manual integration checklist on your Mac

- Install and run the test suite; keep the exact dependency versions printed by `pip freeze` if you encounter an issue.
- Launch UI from the project folder and verify it opens only on localhost.
- Generate the synthetic demo, load its project manifest and run Complete mode.
- Open the HTML report, test the download links and listening previews, and run a second analysis to verify cached files.
- Run a real full-length project on the T9 drive; inspect CPU and RAM, then compare selected LUFS and spectral measurements with an independent meter.
- For Deep mode, install the optional extra and run on representative short clips first; inspect model status and error details. Do not treat model output as certified acoustic measurements.

## Known testing gaps

These tests are a foundation, not exhaustive verification. The nine original scripts are preserved for a future golden-data regression suite. A real aligned audio collection, calibrated meter comparison, stereo lag/delay ground truth, and calibrated or simulated decay cases are needed before making strong accuracy claims. Dependencies are version-bounded rather than locked; platform-specific resolution and optional package compatibility must be validated locally.
