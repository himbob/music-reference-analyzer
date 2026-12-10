# Changelog

## Unreleased

- Automatically select an installed supported Python version during macOS setup.

- Add a half-second stereo-width chart comparing target and reference side/mid ratios in HTML reports, with gain-independent interpretation and gaps for inactive or undefined values.

## 0.1.0 — 2026-12-09

### Added

- Shared modular Python engine and package entry point.
- Native digital measurements, 48 kHz common analysis grid, independent loudness matching, mono/stereo support and explicit missing values.
- Full-mix and stem comparisons, original-gain balance, same-song spectral overlap, optional manual sections and prior-version comparison.
- Auditory texture, vocal ambience proxies and optional deep psychoacoustic models.
- Content-addressed cache, offline reports, local browser interface, Mac shell installers, synthetic demo generator and automated tests.
- Documentation, report schema and original source archive.

### Changed from legacy scripts

Removed hard-coded session paths; consolidated overlapping metrics; standardized window/normalization conventions; replaced mono spectral analysis with channel-power analysis; withheld unmeasurable frequency bands; removed speculative acoustic-space classification.

### Known limitations

Not a native macOS bundle or certified meter. UI and optional deep backend require local integration testing. No source separation, precise masking, automatic mix processing, exact plugin inference, or real-audio legacy parity claims.
