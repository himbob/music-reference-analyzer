# Development roadmap

## v0.1.0 — local analysis foundation

Implemented: modular engine, full mixes and mapped stems, original/matched gain separation, spectral/stereo/dynamic/audio-texture measurements, vocal space proxies, aligned stem overlap, project manifests, explicit sections, prior target comparison, content-addressed cache, CLI, offline reports and a Streamlit interface. Core synthetic tests passed; optional backend and UI remain unverified in the build environment.

## v0.2 — validate and improve reliability

- Run actual macOS Apple Silicon integration and install/UI tests; profile full-length multi-stem projects on the T9 drive.
- Test optional MoSQITo output numerically, document supported dependency versions, and add known reference signals for model comparisons.
- Build a golden regression library with authorized recordings and legacy results. Include varying sample rates, anti-phase, clipping, silence, reverb and source-separated stems.
- Add aligned-stem resummation residual checks, explicit routing/master-bus metadata, and stronger detection of export duration/offset problems.
- Improve UI with role-mapping tables, native path selection, progress count, cancellation, persistent reference catalog and more ergonomic A/B controls.

## v0.3 — advanced production analysis

- Higher-resolution time-frequency and validated perceptual masking model, not just spectral overlap.
- Dedicated sibilance, transient attack/decay, kick/sub/bass interaction, and cross-stem phase/coherence analyses.
- Arrangement activity visualizations and beat-/section-aware matching, validated against manual markers.
- Multiple references and reference distributions; historical trend view across many bounces.
- Fully streaming native loudness/resampling or memory-bounded fallback for unusually long files; benchmark CPU and disk behavior during DAW sessions.

## Later — packaging and distribution

Native macOS wrapper or signed app bundle, dependency pinning/lockfile after platform validation, release automation, model validation, license review of third-party dependencies and legacy scripts, and clear documentation of calibration limits. Consider a DAW plugin only if real-time analysis becomes an explicit requirement.
