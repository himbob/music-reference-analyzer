# User guide

## 1. Exporting from Logic Pro or Pro Tools

Bounce the full mix and reference with their intended mix/master processing. Export target stems as processed groups (vocals, bass, drums, guitars, keys, strings, pads, effects, etc.) with fader/pan/automation retained as appropriate. All stems intended for timeline analysis should start at the same origin and include silence/tails through the common end point. Do not normalize each stem. Record whether the stems were AI-separated, whether a shared bus return is included, and whether master limiting is present. A nonlinear master bus may make the sum of exported stems differ from the full mix.

WAV or AIFF PCM at 44.1 or 48 kHz is preferred. FLAC and other libsndfile-supported formats are accepted; supported compressed formats depend on the installed libsndfile. Mono and stereo are accepted; multichannel audio is rejected. At lower native sample rates unavailable frequency bands are null. No automatic MP4/M4A conversion is provided.

## 2. Starting a project

In the UI, supply existing file paths, not Finder aliases or URLs. Standard Unix symlinks are resolved. An external volume must be mounted under its expected path. To get a path on macOS, drag a file into Terminal or use Finder's Copy as Pathname; do not include shell escape backslashes or quotes in UI fields. Use the optional directory field to list available stem files, then paste their paths into the role mapping.

Use one stem per role per side; combine tracks in the DAW if you want a group-level comparison. Use exact matching role labels across both sides; capitalization is normalized. `vocals`, `vox`, and other explicit vocal/voice roles enable the specialized vocal tail analysis. Different labels are not automatically matched. A source-separated reference may only have `vocals`, `bass`, `drums`, and `other`; do not compare a guitar-only target to a composite `other` stem without acknowledging the mismatch.

## 3. Daily workflow

1. Bounce a new version of your mix/stems with a unique filename or directory.
2. Load your existing manifest and update target paths and project name; leave the reference paths unchanged.
3. Run Quick for frequent mix checks or Complete for stem-level evaluation.
4. Look at overall matched spectral power and mono fold loss first, then matched stem tone and original relative stem balance.
5. Listen to the matched excerpts, preferably the same musical function (verse versus verse, chorus versus chorus).
6. Investigate the largest differences, change the mix, bounce again and compare. Do not treat a delta as an automatic EQ prescription.

The cache reads each file to hash it, but skips computation for unchanged bytes, compatible engine versions and identical options. Cached metrics do not contain audio. Disable cache to rerun every analysis or remove the cache directory to reset. Do not delete your report directories unless you no longer need them.

## 4. Matched sections

Enter a JSON array in the UI's section expander or the manifest. Example:

```json
[
  {"name": "Verse", "target": [8, 30], "reference": [12, 34]},
  {"name": "Chorus", "target": [31, 57], "reference": [42, 66]}
]
```

Seconds are absolute within each audio file. Each region is measured independently; no tempo stretching or beat alignment occurs. Sections of aligned stems use the same region as their own mix. Unconfirmed alignment skips section stems. Different region lengths are permitted, but dynamics and activity statistics may differ because of the selected duration.

## 5. Mix history

Point `--previous` or the UI's previous-report field at a prior `report.json`. Current target measurements are compared to the older target's whole-song measurements. A same-reference-mix flag indicates whether reference audio bytes match; this flag does not verify reference stems. The older report must share the engine fingerprint, schema and match level. Reports are never overwritten. Reanalyze old audio after changing metric definitions.

## 6. Command examples

```bash
source .venv/bin/activate
mixref --project /path/to/project.json --mode quick --output ~/Music/MixRefReports
mixref --project /path/to/project.json --mode complete --previous /path/to/old/report.json
mixref --project /path/to/project.json --mode complete --no-cache --threads 1 --nice 10
```

Options: `--match-lufs` defaults to -23; `--threads` limits numerical-library thread pools; `--nice` lowers Unix scheduling priority; `--cache` changes the cache folder; `--no-cache` bypasses it. Neither nice nor threadpool limits guarantee a particular CPU percentage. Avoid running deep analysis during time-critical recording.

## 7. Troubleshooting

| Symptom | Action |
| --- | --- |
| `python3: command not found` | Install a supported Python distribution from python.org or a package manager; then rerun installation. |
| Installer fails | Read the exact dependency error. Prefer Python 3.11/3.12 and use a fresh `.venv` if changing interpreter. Do not use sudo pip. |
| Local page does not open | Open http://127.0.0.1:8501 manually. If occupied, stop the other server or run `.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502`. |
| File not found | Check T9 volume name, mount state, permissions and path spelling. Do not paste quotes or shell escaping into UI paths. |
| Unsupported audio | Export PCM WAV from the DAW; use mono/stereo and >=8 kHz. |
| Stem overlap absent | Confirm alignment, duration within 50 ms of the full mix, at least two mapped stems, and Complete/Deep mode. |
| Deep measurements missing | Install `.[deep]`, then inspect the report warnings for backend errors. |
| LUFS or tails missing | Audio may be silent, too short, or have no qualifying phrase gaps. Missing is intentional. |
| Installation blocked by Gatekeeper | Run the supplied shell scripts from Terminal after inspecting their contents; do not disable Gatekeeper globally. |

## 8. Local privacy

The app binds to 127.0.0.1 and disables Streamlit usage statistics. Dependencies are installed from package repositories. Audio is read only; no remote analysis API or automatic file upload exists. Keep report/cache folders private. The UI is designed for a trusted single-user computer, not public deployment.
