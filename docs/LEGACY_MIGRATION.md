# Legacy migration and algorithm provenance

All nine supplied files are retained **unchanged** in `legacy/`. They are historical research scripts, not installable modules. Several assume `/mnt/data`, fixed song names, ZIP paths or previous JSON files; do not execute them as part of a normal run. This release ports and reconciles algorithms rather than importing those workflows.

| Legacy file | Replaced by | Change |
| --- | --- | --- |
| `dirtyballs_compare_fixed (1) (2).py` | audio, dynamics, spectral, report | Native loudness retained; whole-mono FFT replaced by shared channel-power Welch analysis. Loudest window changed to explicit max-RMS selection. No KALEO-specific baseline. |
| `dirtyballs_compare_enhanced-1 (2).py` | dynamics, spectral, spatial | L/R lag, band width, shorter RMS movement, and low-confidence delay candidates retained with bounded arrays. |
| `psychoacoustic_music_compare(2).py` | auditory, deep | ERB/entropy/stability/contrast/spatial concepts retained; 48 kHz grid fixes >11 kHz analysis issue; actual MoSQITo models optional. |
| `auditory_fast.py` | auditory | 32 ERB bands, adjacent-active frames, power centroid, fast modulation, ERB distribution and spatial ratios. |
| `extra.py` | spectral, auditory | Common playback-level band power, flatness, amplitude centroid, positive flux and contrast; no fixed filenames. |
| `review.py` | audio, dynamics, spectral | 100 ms block dynamics, active ranges, 0.5 s mono-loss/width/balance/crest; original level kept separately. |
| `vocal_space_analyzer (1) (2).py` | spatial | Phrase-tail RMS, decay slope, color and autocorrelation. Removed speculative room/plate/hall labels; added fit-quality threshold. |
| `vocal_checks.py` | project, engine | Vocal role detection, direct path mapping and reusable output. No ZIP extraction or hard-coded vocal filename. |
| `legacy_checks.py` | tests, original archive | Cross-method regression concept retained. New analytic synthetic tests; exact old-pipeline parity is deferred. |

## Intentional incompatibilities

Numerical parity with all prior JSON files is not expected. The original scripts used several different frequency grids, mono versus stereo energy, window lengths, loudness targets and activity gates. The new schema documents these decisions and invalidates caches when implementation changes. Old and new band fractions, active ranges or psychoacoustic summaries must not be mixed in a single trend chart without reanalysis. The original librosa onset-strength implementation is replaced by positive log-power spectral flux; the two are not numerically identical. Old vocal RT60/space labels are not treated as reliable physical descriptions.

## Regression strategy

The retained scripts provide source provenance, not yet a complete automated legacy parity suite. The synthetic test suite checks analytical relationships (known sinusoid power, gain cancellation, anti-phase behavior, sample-rate bounds), and verifies integration/report/cache behavior. Next: establish a permanent real-audio golden dataset, record both legacy and new results, and classify each difference as intentional or a defect. No real song audio was supplied with these nine scripts in the build turn.
