#!/usr/bin/env python3
"""
Reusable full-mix audio inspector for Dirty Balls / reference comparisons.

Based on dirtyballs_compare_fixed.py, with safe additions borrowed from the
vocal-space analyzer, optimized so it can be reused quickly on full mixes.

Added features:
- lr_best_lag_ms: quick L/R delay/phase-width warning
- band_stereo_stats: stereo width/correlation by broad frequency area
- 3-second and 10-second RMS movement stats, in addition to 30-second movement
- low-confidence delay/echo candidates from amplitude-envelope autocorrelation

Important:
- Delay candidates in a full mix can be fooled by rhythm/drums. Treat them as clues, not proof.
- Reverb RT60 / vocal interval detection are intentionally NOT added here because they are unreliable on full mixes.
"""

import os
import json
import warnings
import argparse

import numpy as np
import soundfile as sf
import pyloudnorm as pyln
import matplotlib.pyplot as plt

try:
    import scipy.signal as sig
except Exception:
    sig = None

bands = [
    ('20-40', 20, 40), ('40-80', 40, 80), ('80-120', 80, 120),
    ('120-250', 120, 250), ('250-500', 250, 500), ('500-1k', 500, 1000),
    ('1-2k', 1000, 2000), ('2-4k', 2000, 4000), ('4-8k', 4000, 8000),
    ('8-16k', 8000, 16000),
]

stereo_bands = [
    ('20-120', 20, 120),
    ('120-500', 120, 500),
    ('500-2k', 500, 2000),
    ('2-8k', 2000, 8000),
    ('8-16k', 8000, 16000),
]


def db10(x):
    return 10 * np.log10(np.maximum(x, 1e-30))


def db20(x):
    return 20 * np.log10(np.maximum(x, 1e-30))


def read_audio(path):
    y, sr = sf.read(path, always_2d=True)
    if not np.issubdtype(y.dtype, np.floating):
        y = y.astype(np.float64)
    else:
        y = y.astype(np.float64, copy=False)
    return y, sr


def integrated_lufs(y, sr):
    meter = pyln.Meter(sr)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return float(meter.integrated_loudness(y))


def window_lufs(y, sr, start, dur=30.0):
    a = int(start * sr)
    b = min(len(y), int((start + dur) * sr))
    if b - a < sr:
        return None
    meter = pyln.Meter(sr)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return float(meter.integrated_loudness(y[a:b]))
    except Exception:
        return None


def loudest_window(y, sr, dur=30.0, step=1.0):
    n = len(y)
    w = int(dur * sr)
    s = int(step * sr)
    if n <= w:
        return 0.0, integrated_lufs(y, sr)
    starts = np.arange(0, n - w + 1, s)
    mono = y.mean(axis=1)
    sq = mono ** 2
    c = np.concatenate([[0], np.cumsum(sq)])
    rms_power = (c[starts + w] - c[starts]) / w
    top_idx = np.argsort(rms_power)[-25:]
    best_start, best_lufs = 0, -999
    for idx in top_idx:
        st = starts[idx] / sr
        l = window_lufs(y, sr, st, dur)
        if l is not None and l > best_lufs:
            best_start, best_lufs = st, l
    return float(best_start), float(best_lufs)


def rms_window_stats(y, sr, dur=30.0, step=1.0):
    mono = y.mean(axis=1)
    w = int(dur * sr)
    s = int(step * sr)
    n = len(mono)
    if n <= w:
        r = 20 * np.log10(np.sqrt(np.mean(mono ** 2)) + 1e-30)
        return float(0), float(r), float(r), [float(r)]
    starts = np.arange(0, n - w + 1, s)
    sq = mono ** 2
    c = np.concatenate([[0], np.cumsum(sq)])
    powers = (c[starts + w] - c[starts]) / w
    vals = 20 * np.log10(np.sqrt(np.maximum(powers, 1e-30)))
    p95 = float(np.percentile(vals, 95))
    p10 = float(np.percentile(vals, 10))
    return float(p95 - p10), p95, p10, vals.tolist()


def rms30_stats(y, sr, dur=30.0, step=1.0):
    return rms_window_stats(y, sr, dur, step)


def _mono_fft_power(y, sr, start=None, dur=None):
    if start is not None:
        a = int(start * sr)
        b = min(len(y), int((start + dur) * sr))
        y = y[a:b]
    mono = y.mean(axis=1).astype(np.float64)
    mono = mono - np.mean(mono)

    # Full-song FFTs are slow and memory-heavy on 4+ minute masters.
    # Use Welch PSD for long windows; use exact FFT for shorter/loudest sections.
    if sig is not None and len(mono) > int(90 * sr):
        nperseg = min(65536, len(mono))
        freqs, power = sig.welch(
            mono, fs=sr, window='hann', nperseg=nperseg,
            noverlap=nperseg // 2, detrend='constant', scaling='spectrum'
        )
        return freqs, power

    win = np.hanning(len(mono))
    x = mono * win
    spec = np.fft.rfft(x)
    power = np.abs(spec) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / sr)
    return freqs, power


def band_fractions(y, sr, start=None, dur=None):
    freqs, power = _mono_fft_power(y, sr, start, dur)
    vals = {}
    total = 0.0
    raw = []
    for label, lo, hi in bands:
        mask = (freqs >= lo) & (freqs < hi)
        p = float(power[mask].sum())
        raw.append((label, p))
        total += p
    for label, p in raw:
        vals[label] = float(db10(p / total)) if total > 0 else -999
    return vals


def spectral_summary(y, sr, start=None, dur=None):
    freqs, spec = _mono_fft_power(y, sr, start, dur)
    mask = (freqs >= 20) & (freqs <= 16000)
    freqs = freqs[mask]
    spec = spec[mask]
    total = spec.sum() + 1e-30
    centroid = float((freqs * spec).sum() / total)
    c = np.cumsum(spec) / total
    roll85 = float(freqs[np.searchsorted(c, 0.85)])
    roll95 = float(freqs[np.searchsorted(c, 0.95)])
    return {'centroid': centroid, 'rolloff85': roll85, 'rolloff95': roll95}


def _limit_for_fast_corr(x, sr, max_seconds=60.0, target_sr=11025):
    """Use center segment and optional resampling for fast correlation."""
    nmax = int(max_seconds * sr)
    if len(x) > nmax:
        mid = len(x) // 2
        a = max(0, mid - nmax // 2)
        x = x[a:a + nmax]
    if sig is not None and sr > target_sr:
        g = np.gcd(sr, target_sr)
        x = sig.resample_poly(x, target_sr // g, sr // g)
        sr = target_sr
    return x, sr


def _lr_lag_ms(L, R, sr, max_lag_ms=50.0):
    if sig is None:
        return None
    L, sr2 = _limit_for_fast_corr(L, sr)
    R, _ = _limit_for_fast_corr(R, sr)
    n = min(len(L), len(R))
    L = L[:n]
    R = R[:n]
    if n < 10 or np.std(L) <= 1e-12 or np.std(R) <= 1e-12:
        return 0.0
    l = L - np.mean(L)
    r = R - np.mean(R)
    max_lag = int((max_lag_ms / 1000.0) * sr2)
    cc = sig.correlate(l, r, mode='full', method='fft')
    lags = np.arange(-len(r) + 1, len(l))
    mask = np.abs(lags) <= max_lag
    lag = int(lags[mask][np.argmax(cc[mask])])
    return float(1000.0 * lag / sr2)


def stereo_stats(y, sr=None, compute_lag=True):
    if y.shape[1] == 1:
        return {'side_mid_db': -999.0, 'lr_corr': 1.0, 'lr_best_lag_ms': 0.0}
    L = y[:, 0]
    R = y[:, 1]
    mid = (L + R) / 2
    side = (L - R) / 2
    p_mid = float(np.mean(mid ** 2)) + 1e-30
    p_side = float(np.mean(side ** 2)) + 1e-30
    side_mid = 10 * np.log10(p_side / p_mid)
    corr = float(np.corrcoef(L, R)[0, 1]) if np.std(L) > 1e-12 and np.std(R) > 1e-12 else 1.0
    lag_ms = _lr_lag_ms(L, R, sr) if (compute_lag and sr is not None) else None
    return {'side_mid_db': float(side_mid), 'lr_corr': corr, 'lr_best_lag_ms': lag_ms}


def band_stereo_stats(y, sr, start=None, dur=None):
    """Fast broad-band side/mid stats from one spectrum of mid/side channels."""
    if start is not None:
        a = int(start * sr)
        b = min(len(y), int((start + dur) * sr))
        y = y[a:b]
    if y.shape[1] == 1:
        return {label: {'side_mid_db': -999.0, 'lr_corr_est': 1.0} for label, _, _ in stereo_bands}

    L = y[:, 0].astype(np.float64)
    R = y[:, 1].astype(np.float64)
    mid = (L + R) / 2.0
    side = (L - R) / 2.0
    mid -= np.mean(mid)
    side -= np.mean(side)

    # Welch avoids huge full-song FFT allocations. Exact FFT is fine for short windows.
    if sig is not None and len(mid) > int(90 * sr):
        nperseg = min(65536, len(mid))
        freqs, pM = sig.welch(mid, fs=sr, window='hann', nperseg=nperseg, noverlap=nperseg // 2, detrend='constant', scaling='spectrum')
        _, pS = sig.welch(side, fs=sr, window='hann', nperseg=nperseg, noverlap=nperseg // 2, detrend='constant', scaling='spectrum')
    else:
        win = np.hanning(len(mid))
        M = np.fft.rfft(mid * win)
        S = np.fft.rfft(side * win)
        pM = np.abs(M) ** 2
        pS = np.abs(S) ** 2
        freqs = np.fft.rfftfreq(len(mid), 1 / sr)

    out = {}
    for label, lo, hi in stereo_bands:
        mask = (freqs >= lo) & (freqs < hi)
        pm = float(pM[mask].sum()) + 1e-30
        ps = float(pS[mask].sum()) + 1e-30
        corr_est = float((pm - ps) / (pm + ps))
        out[label] = {
            'side_mid_db': float(10 * np.log10(ps / pm)),
            'lr_corr_est': corr_est,
        }
    return out


def envelope_autocorr_delay(y, sr, min_ms=45, max_ms=300):
    """Low-confidence delay/slap/rhythm candidate detector for full mixes."""
    if sig is None:
        return []
    mono = y.mean(axis=1).astype(np.float64)
    mono, sr2 = _limit_for_fast_corr(mono, sr, max_seconds=90.0, target_sr=11025)

    # Simple short RMS envelope. This avoids slow librosa processing on long full mixes.
    frame = int(0.046 * sr2)  # ~46 ms
    hop = int(0.012 * sr2)    # ~12 ms
    if frame < 64 or len(mono) < frame * 4:
        return []
    n = 1 + (len(mono) - frame) // hop
    env = np.empty(n, dtype=np.float64)
    for i in range(n):
        x = mono[i * hop:i * hop + frame]
        env[i] = np.sqrt(np.mean(x * x) + 1e-30)
    env = env - np.median(env)
    env[env < 0] = 0
    env = env - np.mean(env)
    if len(env) < 8 or np.std(env) < 1e-9:
        return []

    rate = sr2 / hop
    ac = sig.correlate(env, env, mode='full', method='fft')
    ac = ac[len(ac) // 2:]
    ac = ac / (ac[0] + 1e-30)
    lo = max(1, int((min_ms / 1000.0) * rate))
    hi = min(int((max_ms / 1000.0) * rate), len(ac) - 1)
    if hi <= lo:
        return []
    region = ac[lo:hi]
    peaks, props = sig.find_peaks(region, prominence=0.01, distance=max(1, int(0.025 * rate)))
    candidates = []
    for j, p in enumerate(peaks):
        lag = lo + p
        candidates.append({
            'delay_ms': float(1000.0 * lag / rate),
            'strength': float(ac[lag]),
            'prominence': float(props['prominences'][j]),
            'confidence': 'low_full_mix'
        })
    candidates.sort(key=lambda x: x['strength'], reverse=True)
    return candidates[:8]


def analyze(name, path):
    y, sr = read_audio(path)
    duration = len(y) / sr
    peak = float(20 * np.log10(np.max(np.abs(y)) + 1e-30))
    rms = float(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-30))
    crest = peak - rms
    lufs = integrated_lufs(y, sr)
    lw_start, lw_lufs = loudest_window(y, sr, 30, 1)

    r30, p95_30, p10_30, _ = rms_window_stats(y, sr, 30, 1)
    r10, p95_10, p10_10, _ = rms_window_stats(y, sr, 10, 1)
    r3, p95_3, p10_3, _ = rms_window_stats(y, sr, 3, 0.5)

    st = stereo_stats(y, sr)
    return {
        'sr': sr,
        'duration': duration,
        'integrated_lufs': lufs,
        'loudest30_start': lw_start,
        'loudest30_lufs': lw_lufs,
        'peak_dbfs': peak,
        'rms_dbfs': rms,
        'crest_db': crest,
        **st,
        'rms30_range': r30,
        'rms30_p95': p95_30,
        'rms30_p10': p10_30,
        'rms10_range': r10,
        'rms10_p95': p95_10,
        'rms10_p10': p10_10,
        'rms3_range': r3,
        'rms3_p95': p95_3,
        'rms3_p10': p10_3,
        'bands_full': band_fractions(y, sr),
        'bands_loudest30': band_fractions(y, sr, lw_start, 30),
        'spec_full': spectral_summary(y, sr),
        'spec_loudest30': spectral_summary(y, sr, lw_start, 30),
        'band_stereo_full': band_stereo_stats(y, sr),
        'band_stereo_loudest30': band_stereo_stats(y, sr, lw_start, 30),
        'delay_candidates': envelope_autocorr_delay(y, sr),
    }


BASELINES = {
    'DirtyBalls17': '/mnt/data/DirtyBalls17_50Hz_650Hz.wav',
    'DirtyBalls18': '/mnt/data/DirtyBalls18.wav',
    'DirtyBalls19': '/mnt/data/DirtyBalls19.wav',
    'DirtyBalls20_NoVintageComp': '/mnt/data/DirtyBalls20_NoVintageComp.wav',
    'KALEO_ref': '/mnt/data/01-02 Way down We Go.wav',
}


def run(target_path, target_name=None, out_prefix=None, baseline_json='/mnt/data/audio_metrics_enhanced.json'):
    target_path = os.path.abspath(target_path)
    if target_name is None:
        target_name = os.path.splitext(os.path.basename(target_path))[0]
    if out_prefix is None:
        safe = ''.join(c if c.isalnum() or c in ('_', '-') else '_' for c in target_name)
        out_prefix = f'/mnt/data/{safe}'

    # Always load the old fixed-script metrics first so historical bounces stay available.
    results = {}
    try:
        results.update(json.load(open('/mnt/data/audio_metrics20.json')))
    except Exception:
        pass

    # Then overlay enhanced baseline cache if present. This avoids re-analyzing every
    # historical bounce when inspecting one new file.
    try:
        results.update(json.load(open(baseline_json)))
    except Exception:
        pass

    required_key = 'band_stereo_loudest30'

    # Analyze the new target only. Enhanced baselines should be pre-cached, not recomputed
    # during every fast test run. If the cache is missing, old tonal/loudness comparisons
    # still work; only enhanced stereo-band baseline diffs are skipped.
    results[target_name] = analyze(target_name, target_path)

    # Preserve existing enhanced baseline cache. Do not add temporary targets to it.
    try:
        cache_out = {}
        for name in BASELINES:
            if name in results and required_key in results.get(name, {}):
                cache_out[name] = results[name]
        if cache_out:
            with open(baseline_json, 'w') as f:
                json.dump(cache_out, f, indent=2)
    except Exception:
        pass

    if 'KALEO_ref' in results:
        for region in ['bands_full', 'bands_loudest30']:
            results[f'Diff_{target_name}_minus_KALEO_{region}'] = {
                k: results[target_name][region][k] - results['KALEO_ref'][region][k]
                for k, _, _ in bands
            }
        if 'band_stereo_loudest30' in results.get('KALEO_ref', {}):
            for region in ['band_stereo_full', 'band_stereo_loudest30']:
                results[f'Diff_{target_name}_minus_KALEO_{region}_side_mid_db'] = {
                    k: results[target_name][region][k]['side_mid_db'] - results['KALEO_ref'][region][k]['side_mid_db']
                    for k, _, _ in stereo_bands
                }

    if 'DirtyBalls20_NoVintageComp' in results and target_name != 'DirtyBalls20_NoVintageComp':
        for region in ['bands_full', 'bands_loudest30']:
            results[f'Diff_{target_name}_minus_DB20_{region}'] = {
                k: results[target_name][region][k] - results['DirtyBalls20_NoVintageComp'][region][k]
                for k, _, _ in bands
            }
        if 'band_stereo_loudest30' in results.get('DirtyBalls20_NoVintageComp', {}):
            for region in ['band_stereo_full', 'band_stereo_loudest30']:
                results[f'Diff_{target_name}_minus_DB20_{region}_side_mid_db'] = {
                    k: results[target_name][region][k]['side_mid_db'] - results['DirtyBalls20_NoVintageComp'][region][k]['side_mid_db']
                    for k, _, _ in stereo_bands
                }

    metrics_path = f'{out_prefix}_metrics.json'
    with open(metrics_path, 'w') as f:
        json.dump(results, f, indent=2)

    # Old band chart.
    labels = [b[0] for b in bands]
    idx = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(12, 5))
    names = [n for n in ['DirtyBalls17', 'DirtyBalls18', 'DirtyBalls19', 'DirtyBalls20_NoVintageComp', target_name, 'KALEO_ref'] if n in results]
    for name in names:
        vals = [results[name]['bands_loudest30'][lab] for lab in labels]
        ax.plot(idx, vals, marker='o', label=name)
    ax.set_xticks(idx)
    ax.set_xticklabels(labels, rotation=35, ha='right')
    ax.set_ylabel('Band energy fraction (dB, louder section)')
    ax.set_title(f'{target_name} vs KALEO: loudest 30 sec band balance')
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    bands_png = f'{out_prefix}_vs_kaleo_bands.png'
    fig.savefig(bands_png, dpi=160)
    plt.close(fig)

    # Old 30-sec loudness movement chart.
    chart_paths = dict(BASELINES)
    chart_paths[target_name] = target_path
    fig, ax = plt.subplots(figsize=(12, 5))
    for name, path in chart_paths.items():
        if not os.path.exists(path):
            continue
        y, sr = read_audio(path)
        mono = y.mean(axis=1)
        w = int(30 * sr)
        s = int(1 * sr)
        if len(mono) <= w:
            continue
        starts = np.arange(0, len(mono) - w + 1, s)
        sq = mono ** 2
        c = np.concatenate([[0], np.cumsum(sq)])
        vals = 20 * np.log10(np.sqrt(np.maximum((c[starts + w] - c[starts]) / w, 1e-30)))
        ax.plot(starts / sr, vals, label=name)
    ax.set_xlabel('Time (sec)')
    ax.set_ylabel('30 sec RMS dBFS')
    ax.set_title('30-second loudness movement / density')
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    loud_png = f'{out_prefix}_kaleo_loudness_curve.png'
    fig.savefig(loud_png, dpi=160)
    plt.close(fig)

    # New band-by-band stereo width chart.
    stereo_labels = [b[0] for b in stereo_bands]
    x = np.arange(len(stereo_labels))
    fig, ax = plt.subplots(figsize=(11, 5))
    for name in names:
        if 'band_stereo_loudest30' not in results.get(name, {}):
            continue
        vals = [results[name]['band_stereo_loudest30'][lab]['side_mid_db'] for lab in stereo_labels]
        ax.plot(x, vals, marker='o', label=name)
    ax.set_xticks(x)
    ax.set_xticklabels(stereo_labels, rotation=25, ha='right')
    ax.set_ylabel('Side/Mid dB by band')
    ax.set_title(f'{target_name} vs KALEO: band-by-band stereo width')
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    stereo_png = f'{out_prefix}_band_stereo_width.png'
    fig.savefig(stereo_png, dpi=160)
    plt.close(fig)

    summary = {
        'target': results[target_name],
        'KALEO_ref': results.get('KALEO_ref'),
        'diff_target_minus_kaleo_loudest30': results.get(f'Diff_{target_name}_minus_KALEO_bands_loudest30'),
        'diff_target_minus_kaleo_band_stereo_loudest30_side_mid_db': results.get(f'Diff_{target_name}_minus_KALEO_band_stereo_loudest30_side_mid_db'),
        'diff_target_minus_DB20_loudest30': results.get(f'Diff_{target_name}_minus_DB20_bands_loudest30'),
        'files': {
            'metrics_json': metrics_path,
            'bands_png': bands_png,
            'loudness_png': loud_png,
            'band_stereo_width_png': stereo_png,
        },
        'notes': {
            'delay_candidates': 'Low-confidence on full mixes; may reflect rhythm/drums rather than delay.',
            'reverb_rt60': 'Not included because it is unreliable on full mixes.'
        }
    }
    print(json.dumps(summary, indent=2)[:12000])
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('target_path')
    ap.add_argument('--name', default=None)
    ap.add_argument('--out-prefix', default=None)
    args = ap.parse_args()
    run(args.target_path, args.name, args.out_prefix)
