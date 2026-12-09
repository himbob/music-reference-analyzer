# Synthetic demo — mix analysis

Mode: complete; matched to -23 LUFS. All deltas target minus reference.

## Key full-mix measurements

| Metric | Target | Reference | Delta |
|---|---:|---:|---:|
| basic.crest_db | 10.03 | 11.39 | -1.36 |
| basic.integrated_lufs | -19.38 | -21.49 | 2.10 |
| basic.lra_lu | 1.63 | 1.76 | -0.14 |
| basic.max_rms_passage_lufs | -19.38 | -21.49 | 2.10 |
| basic.rms_dbfs | -20.20 | -22.48 | 2.28 |
| basic.sample_peak_dbfs | -10.17 | -11.08 | 0.92 |
| basic.true_peak_est_dbtp | -10.16 | -11.08 | 0.92 |
| dynamics.ranges.3.active_range_db | 0.11 | 0.19 | -0.08 |
| dynamics.ranges.30.all_range_db | — | — | — |
| spectral.full.matched_band_power_dbfs.1-2k | -149.40 | -148.40 | -1.00 |
| spectral.full.matched_band_power_dbfs.120-250 | -78.51 | -77.15 | -1.36 |
| spectral.full.matched_band_power_dbfs.2-4k | -168.27 | -168.73 | 0.46 |
| spectral.full.matched_band_power_dbfs.20-40 | -87.30 | -87.92 | 0.62 |
| spectral.full.matched_band_power_dbfs.250-500 | -116.01 | -116.07 | 0.06 |
| spectral.full.matched_band_power_dbfs.4-8k | -180.39 | -180.47 | 0.07 |
| spectral.full.matched_band_power_dbfs.40-80 | -28.77 | -29.59 | 0.82 |
| spectral.full.matched_band_power_dbfs.500-1k | -33.82 | -31.71 | -2.10 |
| spectral.full.matched_band_power_dbfs.8-16k | -180.34 | -180.19 | -0.15 |
| spectral.full.matched_band_power_dbfs.80-120 | -26.55 | -27.21 | 0.66 |
| stereo.lr_correlation | 1.00 | 1.00 | 0.00 |
| stereo.lr_lag_candidate_ms | 0.00 | 0.00 | 0.00 |
| stereo.lr_lag_strength | 1.00 | 1.00 | 0.00 |
| stereo.mono_fold_loss_db | 0.00 | -0.00 | 0.00 |
| stereo.right_left_db | 0.00 | 0.00 | 0.00 |
| stereo.side_mid_db | -300.00 | -300.00 | 0.00 |

## Stem balance deltas

- bass: RMS 0.64 dB; LUFS 0.82 LU
- drums: RMS -2.28 dB; LUFS -2.10 LU
- vocals: RMS -2.28 dB; LUFS -2.10 LU

## Listening priorities


## Limitations and warnings

- Stem offsets are non-additive. Meaningful only with original exported levels and comparable routing/master-bus processing; never normalize each stem before export.

See report.json and metrics.csv for complete measurements, including per-stem and section comparisons.
