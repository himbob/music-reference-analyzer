# Metric definitions and interpretation

All deltas are **target minus reference** unless explicitly marked as a same-song stem A minus stem B ratio. Null means missing or inapplicable, not zero. Numerical floor for finite dB calculations is -300 dB. Do not interpret floor values as measured noise floors. All metrics are calculated from digital files, not sound pressure at your listening position.

## Original-level meters

| Metric | Definition / unit | Notes |
| --- | --- | --- |
| Integrated LUFS | pyloudnorm BS.1770-style gated loudness on native samples | Shorter than 0.4 s, silence or gated-out audio can be null. Native mono/stereo conventions differ. |
| RMS dBFS | `10 log10(mean(x²))`, all samples and channels | Includes silent regions. |
| Sample peak dBFS | `20 log10(max(abs(x)))` | Not intersample peak. |
| Estimated true peak dBTP | Max native and 4× polyphase interpolated absolute sample amplitude | Approximation with chunk overlap; not a certified true-peak meter. |
| Crest factor dB | Sample peak − RMS | Not the compressor ratio or gain reduction. |
| LRA LU | pyloudnorm `loudness_range` | Null below 3 seconds or without valid loudness; not an independent meter validation. |
| Samples at/above full scale | Count of channel samples with `abs(x) >= 1` | Does not prove audible clipping or reconstruct a clipped waveform. |
| Level match gain dB | Match target − integrated LUFS | Default -23 LUFS; virtual only. |

## Dynamics and time dependence

RMS uses 100 ms native-sample blocks. Rolling windows of 0.4, 1, 3, 10 and 30 seconds use complete blocks, with a 100 ms step. Each distribution includes p10, median, p90 and p95 and p95 − p10 range. Active windows are within 30 dB of the 95th percentile and above a -120 dBFS floor. The all-window distribution includes silence. The last partial block appears in the half-second timeline, not fixed-duration rolling windows. Timeline rows carry time, duration, RMS, virtual matched RMS, local stereo, activity and crest. Activity is relative to a file's 100 ms p95; compare arrangement and export silence.

Maximum RMS passage: independently selected 30 s window of highest channel-mean power (100 ms steps), or the whole shorter clip. Its integrated LUFS is also measured, but this is **not** a search for the highest possible LUFS passage. Cross-song sections are independent; use manual matching for equivalent musical parts.

## Stereo and mono compatibility

For stereo, `M = (L+R)/2` and `S = (L−R)/2`. Channel mean power equals `E[M²]+E[S²]`. Side/mid ratio is `10 log10(E[S²]/E[M²])`; mono or zero mid can make the ratio undefined. Mono fold-down loss is `10 log10(E[M²]/E[channel²])`, using averaging (not summing). Right/left balance is `10 log10(E[R²]/E[L²])`. Global Pearson correlation is null for mono or degenerate channels. Local energy correlation proxy `(E[M²]−E[S²])/(E[M²]+E[S²])` is not identical to Pearson correlation with unequal levels or DC. Negative-correlation window percentage describes active half-second rows. The HTML report plots active half-second side/mid ratios for target and reference on the same elapsed-seconds axis. Higher values indicate more side energy relative to mid; overall gain and loudness matching do not change this ratio. Mono inputs and undefined ratios are omitted, and tracks are not automatically aligned by musical section. Lag is the strongest positive cross-correlation candidate within ±50 ms on a bounded, resampled center excerpt; it is ambiguous for periodic signals.

## Frequency-domain measurements

Native audio is polyphase-resampled to 48 kHz. Welch power densities (Hann, up to 8192 samples, 50% overlap, 8192-point FFT, DC detrended) are integrated over bins and time-weighted in 0.5 s blocks. Very short clips have limited actual spectral resolution even with zero-padding. Native Nyquist limits invalidate unavailable bands. Full and maximum-RMS-passage values are separate.

- Bands: 20–40, 40–80, 80–120, 120–250, 250–500, 500–1000, 1–2k, 2–4k, 4–8k, 8–16k Hz.
- Relative band fraction: `10 log10(band power / total supported 20–16000 Hz power)`. Fractions are not directly subtracted when coverage differs.
- Matched band power: `10 log10(band power) + G`, in approximate dBFS; independent match per file. Relative band fractions and matched absolute power are distinct.
- Power centroid: frequency weighted by power. Rolloff85/95: frequency below which 85/95% of supported power lies.
- Stereo band side/mid and mono-fold ratios: same definitions as global, for 20–120, 120–500, 500–2k, 2–8k, 8–16k Hz.
- Plot curve: logarithmic bin groups over frequency, mean power density in matched dBFS/Hz. Not a direct EQ transfer curve. Missing or very narrow bins can leave gaps.

## Auditory texture (Complete/Deep)

Adapted from the original 32-band ERB scripts. Mid-channel STFT uses a 3072-sample Hann window (64 ms at 48 kHz), 1536-sample hop, no centered padding, area-normalized triangular filters spanning 30 Hz–15 kHz. Native rate below 32 kHz skips this module. Activity gate: nonzero STFT energy and at least 0.001 of the 95th percentile. Adjacent-frame measures only use truly consecutive active frames.

| Descriptor | Definition |
| --- | --- |
| ERB distribution | Active-frame ERB energy normalized to sum one. Filters overlap and are area normalized; not literal physical energy shares. |
| Entropy / occupancy | Shannon entropy normalized by log2(32); fraction of bands above 1% normalized energy. |
| Stability | Cosine similarity of adjacent active auditory distributions. |
| Positive ERB flux | RMS of positive frame-to-frame changes in ERB log power. |
| Positive spectral flux | Mean positive frame-to-frame changes in FFT log power. |
| 500 Hz crowding | ERB center-range power ratio 400–650 / 180–400 Hz. |
| Forwardness | 1.5–4 kHz / 200–1000 Hz ratio. |
| Presence | 1.8–3.2 kHz / 700–1500 Hz ratio. |
| Air | 7–14 kHz / 1–4 kHz ratio. |
| Power / amplitude centroid | Frequency centroid using squared magnitude or magnitude. |
| Flatness | Geometric/arithmetic mean of FFT power in 80 Hz–14 kHz. |
| Contrast | Median of seven octave-region 90th–10th percentile log power differences. |
| Spatial ratios | Short-time side/mid ratios in 150–1000, 1–4k, 4–14k Hz. |
| Fast / slow modulation | Butterworth octave bands, 500 Hz block-RMS envelopes, Welch modulation power 30–150 Hz or 0.5–8 Hz divided by 0.5–150 Hz power; weighted by signal-band energy. |

These descriptors are proxies. Fast modulation is not certified roughness; slow modulation is not standardized fluctuation strength. Presence and air do not directly measure intelligibility or sibilance. Pure tones, noise, silence and anti-phase mid cancellation need special care.

## Delay and vocal ambience (Complete/Deep)

Delay candidates are peaks in RMS envelope autocorrelation, 45–300 ms, analyzed on at most 90 s of mid audio. Rhythmic repetition can trigger identical results. Strength and prominence are not probabilities; confidence is low.

Vocal tail analysis is applied to explicitly vocal-like roles. It uses a 24 kHz mid signal, smoothed RMS activity threshold 28 dB below p95, minimum 180 ms phrases and gaps, at most 1.8 s of candidate tail, and >=250 ms usable tail. Body/tail power ratio and four broad color fractions are calculated across detected segments. A negative dB/sec slope is extrapolated to -60 dB only when the fit has R² >=0.5 and yields 0.15–6 s. This is a decay proxy, not physical RT60. Breath, sustained syllables, other instruments and separation artifacts can invalidate interpretation. No qualifying gaps or decay fits yields null. No inferred reverb plugin/type or wet/dry percentage is output.

## Stem balance and overlap

Original-gain RMS offset = stem RMS dBFS − its own mix RMS dBFS. LUFS offset is analogous. These are level offsets, not additive energy contributions. Differing export lengths, stereo/mono pan laws, nonlinear master processing and FX routing can change them. Independent per-stem level matching is used only for tonal comparison.

Overlap requires alignment confirmation and duration within 50 ms of the mix. For each pair, compare 0.5 s frame powers over mutually available bands. A stem is active above its own p95 power minus 30 dB and an absolute floor. On coactive frames, normalize each stem's band vector by its total. `sum(min(A_i,B_i))` yields overlap coefficient 0–1. Also report coactive fraction, mean per-band overlap contributions, and median raw A−B band-level differences where both have measurable energy. Matching role pairs are compared between songs using overlap median/coactive fraction differences, never by timestamp matching across songs. This is spectral competition evidence, not psychoacoustic masking, temporal fine structure, causal audibility or cross-stem phase estimation.

## Deep optional models

MoSQITo stationary Zwicker loudness (sone), DIN sharpness (acum), and Daniel-Weber roughness (asper). Up to six unique 1 s windows centered at 12, 28, 44, 60, 76 and 90% of the file/region. Each full analyzed region's mid RMS is scaled to synthetic 0.2 Pa RMS (80 dB SPL equivalent). All models use the common 48 kHz grid. These relative models are not physically calibrated SPL measurements. Different arrangement/window content can dominate. Failed windows and absent dependencies are explicitly reported. Backend untested in the delivery environment.

## Interpretation rules

Matched full-band differences of >=3 dB, additional mono loss of >=2 dB, active 3-second range differences >=3 dB, vocal tail differences >=4 dB and relative stem balance differences >=3 dB generate audition prompts. These thresholds are heuristic, not industry standards. No quality score or automatic processing is applied.
