# Music Reference Analyzer

**Version 0.1.0 — local Python application for mix, mastering and stem reference analysis.**

Music Reference Analyzer brings nine existing analysis scripts into a common, reusable engine. It reads audio directly from your Mac (including an external T9 drive), compares your mix and mapped stems against a reference, and writes a self-contained diagnostic report. It does not modify the source files, run a cloud service, or need a DAW running.

## Quick start on macOS

Recommended: Python 3.11 or 3.12, a Terminal window, and available disk space for the isolated Python environment and reports. Internet access is needed for the initial dependency installation; the analysis itself is local/offline.

1. Unzip the project to a directory you control. Open Terminal, type `cd `, drag the extracted `music-reference-analyzer` folder into Terminal, and press Return.
2. Run:

   ```bash
   chmod +x install.command launch.command
   ./install.command
   ```

   This creates `.venv`, installs the core engine and browser UI, then runs the automated test suite. It does not install anything into your system Python environment.
3. Start the application:

   ```bash
   ./launch.command
   ```

   Open **http://127.0.0.1:8501** in your browser. Stop with Control-C in Terminal. The UI is bound to loopback, not your LAN.
4. Enter the path of your full mix and your reference full mix. Add optional stem mappings, using the same role names on each side. Press **Run analysis**.

If `python3` selects an unsupported Python version, use `PYTHON=python3.12 ./install.command` (assuming Python 3.12 is installed). See [Installation and troubleshooting](docs/USER_GUIDE.md).

## Example stem mappings

Use one `role=path` per line. Filenames can contain spaces. Use original-level, processed group/stem bounces, not individually normalized audio.

```text
vocals=/Volumes/T9/music_production/My Song/Stems/Vox.wav
bass=/Volumes/T9/music_production/My Song/Stems/Bass.wav
drums=/Volumes/T9/music_production/My Song/Stems/Drums.wav
```

Map the equivalent reference stems using `vocals`, `bass`, `drums`, etc. Unmatched stems remain in the detailed report. Confirm common start/end only if exports really share the full mix timeline. Mark AI-separated stems explicitly. The app does not separate audio by itself.

## Analysis modes

| Mode | Modules |
| --- | --- |
| Quick | Original gain, integrated LUFS, RMS/crest/sample peaks, stereo/mono, spectral power and max-RMS passage, half-second timelines, stem balance |
| Complete (default) | Quick plus estimated true peak, LRA, auditory/ERB texture, spectral flux/contrast/flatness, modulation, delay candidates, vocal-tail proxies, aligned inter-stem spectral overlap |
| Deep | Complete plus optional sampled MoSQITo Zwicker loudness, DIN sharpness and Daniel-Weber roughness at synthetic calibration |

Install the optional deep backend separately:

```bash
.venv/bin/python -m pip install -e '.[deep]'
```

Missing or failed optional metrics are identified in the report; they are not silently filled with numbers. See [metric definitions](docs/METRICS.md) for precise scopes and limitations.

## Output

Each run writes a unique timestamped folder containing:

- `report.html`: offline, interactive disclosure sections, spectral and time-series plots, prioritized listening prompts.
- `report.json`: versioned complete measurements, per-file metadata, unmatched stems, time frames, optional models, diagnostics.
- `metrics.csv`: comparable scalar rows for full mix, matched stems, sections and previous target version.
- `summary.md`: compact diagnostic summary to share for further mix interpretation.
- `project.json`: reusable project manifest containing resolved local file paths.

The UI can load a saved manifest and prepare short, globally level-matched listening excerpts. No audio is embedded in exported reports. Reports and caches contain local paths and derived measurements, so review them before sharing.

## Command-line interface

The command-line interface and UI use the identical analysis engine.

```bash
source .venv/bin/activate
mixref --target '/Volumes/T9/My Mix.wav' --reference '/Volumes/T9/Reference.wav' \
  --name 'My Mix 6' --mode complete --output ~/Music/MixRefReports
mixref --project examples/project.example.json --mode complete --nice 10
```

Edit the example paths before running that manifest. See `mixref --help` for cache, thread, level matching and previous-report options. `python -m mixref` is equivalent.

## Try without your own audio

```bash
.venv/bin/python examples/make_demo.py
.venv/bin/mixref --project examples/demo_audio/project.json --mode complete --output reports
```

The generator creates deterministic synthetic tones and drum-like envelopes, not commercial music. Open the printed HTML report path in your browser.

## Architecture and project documentation

- [User guide](docs/USER_GUIDE.md) — DAW export, setup, CLI and repeatable workflow.
- [Architecture](docs/ARCHITECTURE.md) — package boundaries, normalization, data flow and cache decisions.
- [Metric definitions](docs/METRICS.md) — measurement formulas, units and caveats.
- [Legacy migration](docs/LEGACY_MIGRATION.md) — mapping from all nine original scripts, intentional changes and deferred parity work.
- [Report schema](docs/REPORT_SCHEMA.md) — keys, null handling, machine-readable data.
- [Testing and validation](docs/TESTING.md) — verified vs unverified features.
- [Roadmap](docs/ROADMAP.md) and [changelog](CHANGELOG.md).

## Important limitations

This is a first working core release, not a calibrated laboratory instrument or an automatic mixing engineer. Numerical differences can arise from arrangement, tuning, performance, processing, source separation and mastering rather than mix mistakes. Spectral overlap is not a proven psychoacoustic masking measurement. A vocal tail is not an isolated impulse response. True peak is an estimate, not a certified compliance meter. The software cannot recover exact plugin settings. No validated per-song quality score is included.

The core was exercised with synthetic inputs in a Linux Python environment. macOS installation, browser UI rendering and the optional MoSQITo backend require local validation. See the testing document for exact status.
