#!/usr/bin/env python3
"""
Reusable vocal ambience analyzer.
Compares a target vocal stem against a reference vocal stem and estimates:
- loudness / peak / RMS / crest
- stereo width and correlation
- tail amount after vocal phrases (wet/space proxy)
- decay time / RT60 proxy from vocal phrase tails
- short slap/delay candidates from amplitude-envelope autocorrelation
- tail spectral darkness vs vocal body

Limitations: this estimates reverb/delay from finished vocal stems, not from isolated reverb returns.
Results are approximate and should be checked by ear.
"""
import os, json, argparse, warnings
from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple, Optional

import numpy as np
import soundfile as sf
import scipy.signal as sig
import matplotlib.pyplot as plt

try:
    import pyloudnorm as pyln
except Exception:
    pyln = None
try:
    import librosa
except Exception:
    librosa = None


def db(x, floor=1e-30):
    return 20.0 * np.log10(np.maximum(x, floor))

def db_power(x, floor=1e-30):
    return 10.0 * np.log10(np.maximum(x, floor))

def read_audio(path, target_sr=22050):
    y, sr = sf.read(path, always_2d=True)
    y = y.astype(np.float64)
    # normalize integer safety already handled by sf; avoid changing level
    if target_sr and sr != target_sr:
        # resample per channel
        g = np.gcd(sr, target_sr)
        up, down = target_sr // g, sr // g
        y = sig.resample_poly(y, up, down, axis=0)
        sr = target_sr
    return y, sr

def integrated_lufs(y, sr):
    if pyln is None:
        return None
    meter = pyln.Meter(sr)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        try:
            return float(meter.integrated_loudness(y))
        except Exception:
            return None

def basic_stats(y, sr):
    peak = float(db(np.max(np.abs(y))))
    rms = float(db(np.sqrt(np.mean(y**2))))
    crest = peak - rms
    dur = len(y) / sr
    mono = y.mean(axis=1)
    stats = dict(duration_sec=float(dur), peak_dbfs=peak, rms_dbfs=rms, crest_db=float(crest), integrated_lufs=integrated_lufs(y, sr))
    if y.shape[1] >= 2:
        L, R = y[:,0], y[:,1]
        mid, side = (L+R)/2.0, (L-R)/2.0
        stats['side_mid_db'] = float(db(np.sqrt(np.mean(side**2)) / (np.sqrt(np.mean(mid**2)) + 1e-30)))
        stats['lr_corr'] = float(np.corrcoef(L, R)[0,1]) if np.std(L) > 1e-12 and np.std(R) > 1e-12 else 1.0
        # short inter-channel offset check, useful for stereo delay/width effects
        max_lag = int(0.050 * sr)
        seg = mono
        # use central 80% for speed/stability
        a = int(0.1 * len(L)); b = int(0.9 * len(L))
        l = L[a:b] - np.mean(L[a:b]); r = R[a:b] - np.mean(R[a:b])
        cc = sig.correlate(l, r, mode='full', method='fft')
        lags = np.arange(-len(r)+1, len(l))
        mask = np.abs(lags) <= max_lag
        lag = int(lags[mask][np.argmax(cc[mask])])
        stats['lr_best_lag_ms'] = float(1000 * lag / sr)
    else:
        stats['side_mid_db'] = -999.0
        stats['lr_corr'] = 1.0
        stats['lr_best_lag_ms'] = 0.0
    return stats

def frame_rms_db(mono, sr, frame=2048, hop=512):
    if librosa is not None:
        rms = librosa.feature.rms(y=mono, frame_length=frame, hop_length=hop, center=True)[0]
    else:
        # simple frame rms
        n = 1 + max(0, (len(mono) - frame) // hop)
        rms = np.empty(n)
        for i in range(n):
            x = mono[i*hop:i*hop+frame]
            rms[i] = np.sqrt(np.mean(x*x) + 1e-30)
    times = np.arange(len(rms)) * hop / sr
    return times, db(rms)

def smooth(x, n):
    if n <= 1: return x
    k = np.ones(n) / n
    return np.convolve(x, k, mode='same')

def intervals_from_rms(times, rms_db, top_db=28.0, min_len=0.18, merge_gap=0.18):
    # threshold relative to 95th percentile vocal RMS, robust to stem silence
    hi = np.percentile(rms_db, 95)
    thresh = hi - top_db
    active = rms_db > thresh
    intervals = []
    start = None
    for i, val in enumerate(active):
        if val and start is None: start = i
        if (not val or i == len(active)-1) and start is not None:
            end = i if not val else i+1
            t0, t1 = times[start], times[min(end, len(times)-1)]
            if t1 - t0 >= min_len:
                intervals.append([float(t0), float(t1)])
            start = None
    # merge close intervals
    merged = []
    for iv in intervals:
        if not merged or iv[0] - merged[-1][1] > merge_gap:
            merged.append(iv)
        else:
            merged[-1][1] = iv[1]
    return merged, float(thresh), float(hi)

def band_power(x, sr, bands):
    if len(x) < 1024: return {k: None for k,_,_ in bands}
    x = x - np.mean(x)
    win = np.hanning(len(x))
    spec = np.abs(np.fft.rfft(x * win))**2
    freqs = np.fft.rfftfreq(len(x), 1/sr)
    total = spec[(freqs >= 80) & (freqs <= 12000)].sum() + 1e-30
    out = {}
    for name, lo, hi in bands:
        p = spec[(freqs >= lo) & (freqs < hi)].sum()
        out[name] = float(db_power(p / total))
    return out

def estimate_tail_metrics(y, sr, intervals, max_tail=1.8):
    mono = y.mean(axis=1)
    times, rms_db = frame_rms_db(mono, sr)
    rms_s = smooth(rms_db, max(1, int(0.08 / (times[1]-times[0])) if len(times)>1 else 1))
    body_vals, tail_vals = [], []
    rt60_vals = []
    tail_segments, body_segments = [], []
    for idx, (t0, t1) in enumerate(intervals):
        next_start = intervals[idx+1][0] if idx+1 < len(intervals) else len(mono)/sr
        tail_start = t1 + 0.05
        tail_end = min(t1 + max_tail, next_start - 0.05, len(mono)/sr)
        if tail_end - tail_start < 0.25:
            continue
        body_start = max(t0, t1 - 0.65)
        body_end = max(body_start + 0.10, t1 - 0.05)
        ba, bb = int(body_start*sr), int(body_end*sr)
        ta, tb = int(tail_start*sr), int(tail_end*sr)
        if bb > ba and tb > ta:
            body = mono[ba:bb]
            tail = mono[ta:tb]
            body_rms = np.sqrt(np.mean(body**2)+1e-30)
            tail_rms = np.sqrt(np.mean(tail**2)+1e-30)
            body_vals.append(body_rms); tail_vals.append(tail_rms)
            body_segments.append(body.copy()); tail_segments.append(tail.copy())
        # decay fit from frame envelope in tail window
        mask = (times >= tail_start) & (times <= tail_end)
        if np.sum(mask) >= 8:
            tt = times[mask] - tail_start
            yy = rms_s[mask]
            # use monotonically falling-ish upper envelope by starting near max and fitting until noise
            if np.max(yy) - np.min(yy) >= 6:
                # Fit points below peak and above peak-25 dB to estimate slope
                peak_i = np.argmax(yy)
                tt2 = tt[peak_i:]
                yy2 = yy[peak_i:]
                if len(yy2) >= 8:
                    upper = yy2[0]
                    fitmask = yy2 > (upper - 25)
                    if np.sum(fitmask) >= 6:
                        m, b = np.polyfit(tt2[fitmask], yy2[fitmask], 1)
                        if m < -3.0:  # dB/sec
                            rt60_vals.append(float(-60.0 / m))
    if body_vals and tail_vals:
        body_rms = np.sqrt(np.mean(np.square(body_vals)))
        tail_rms = np.sqrt(np.mean(np.square(tail_vals)))
        tail_to_body_db = float(db(tail_rms / (body_rms + 1e-30)))
    else:
        tail_to_body_db = None
    # tail/body spectral darkness
    bands = [('low_120_300',120,300),('body_300_1200',300,1200),('presence_2_5k',2000,5000),('air_5_10k',5000,10000)]
    tail_band = band_power(np.concatenate(tail_segments) if tail_segments else np.zeros(1), sr, bands)
    body_band = band_power(np.concatenate(body_segments) if body_segments else np.zeros(1), sr, bands)
    tail_minus_body = {k: (tail_band[k]-body_band[k] if tail_band[k] is not None and body_band[k] is not None else None) for k in tail_band}
    # summarize RT60 robustly; it is a proxy from source stem tails
    rt60 = None
    if rt60_vals:
        vals = np.array(rt60_vals)
        vals = vals[(vals > 0.15) & (vals < 6.0)]
        if len(vals):
            rt60 = float(np.median(vals))
    return {
        'interval_count': len(intervals),
        'tail_to_body_db': tail_to_body_db,
        'rt60_proxy_sec': rt60,
        'tail_band_fraction_db': tail_band,
        'body_band_fraction_db': body_band,
        'tail_minus_body_db': tail_minus_body,
        'usable_tail_count': len(tail_vals)
    }

def envelope_autocorr_delay(mono, sr, min_ms=45, max_ms=300):
    # Onset/envelope autocorrelation for short delay/slap candidates.
    # Not proof: musical rhythm can create peaks; use as candidate list only.
    if librosa is not None:
        hop = 256
        env = librosa.onset.onset_strength(y=mono, sr=sr, hop_length=hop)
        env = np.asarray(env, dtype=float)
        env = env - np.median(env)
        env[env < 0] = 0
        env = sig.detrend(env)
        rate = sr / hop
    else:
        times, rms_db = frame_rms_db(mono, sr, frame=1024, hop=256)
        env = np.maximum(0, rms_db - np.percentile(rms_db, 50))
        env = sig.detrend(env)
        rate = sr / 256
    if np.std(env) < 1e-9:
        return []
    ac = sig.correlate(env, env, mode='full', method='fft')
    ac = ac[len(ac)//2:]
    ac = ac / (ac[0] + 1e-30)
    lo, hi = int((min_ms/1000)*rate), int((max_ms/1000)*rate)
    lo = max(lo, 1); hi = min(hi, len(ac)-1)
    if hi <= lo: return []
    region = ac[lo:hi]
    # find local peaks; prominence threshold lenient
    peaks, props = sig.find_peaks(region, prominence=0.01, distance=max(1, int(0.025*rate)))
    candidates = []
    for p in peaks:
        lag = lo + p
        candidates.append((1000*lag/rate, float(ac[lag]), float(props['prominences'][list(peaks).index(p)])))
    candidates.sort(key=lambda x: x[1], reverse=True)
    return [{'delay_ms': float(a), 'strength': float(b), 'prominence': float(c)} for a,b,c in candidates[:8]]

def classify_space(metrics):
    tail_db = metrics['tail']['tail_to_body_db']
    rt = metrics['tail']['rt60_proxy_sec']
    delays = metrics['delay_candidates']
    top_delay = delays[0]['delay_ms'] if delays else None
    width = metrics['basic']['side_mid_db']
    tail_color = metrics['tail']['tail_minus_body_db']
    air_delta = tail_color.get('air_5_10k') if tail_color else None

    tags = []
    if top_delay is not None and 70 <= top_delay <= 160:
        tags.append(f'short slap candidate around {top_delay:.0f} ms')
    elif top_delay is not None and 160 < top_delay <= 260:
        tags.append(f'longer slap/echo candidate around {top_delay:.0f} ms')
    if rt is not None:
        if rt < 0.7:
            tags.append('short room / ambience decay')
        elif rt < 1.4:
            tags.append('short plate or chamber-like decay')
        elif rt < 2.3:
            tags.append('plate / medium hall decay')
        else:
            tags.append('long hall-like decay')
    if air_delta is not None and air_delta < -2:
        tags.append('dark/damped tail')
    if width > -10:
        tags.append('stereo ambience present')
    else:
        tags.append('mostly centered/mono ambience')
    if tail_db is not None:
        if tail_db < -24:
            tags.append('low wet amount')
        elif tail_db < -17:
            tags.append('moderate wet amount')
        else:
            tags.append('high wet amount')
    return tags

def analyze_file(path, name=None, target_sr=22050):
    y, sr = read_audio(path, target_sr=target_sr)
    mono = y.mean(axis=1)
    times, rms_db = frame_rms_db(mono, sr)
    intervals, thresh, hi = intervals_from_rms(times, smooth(rms_db, 3), top_db=28.0)
    tail = estimate_tail_metrics(y, sr, intervals)
    delays = envelope_autocorr_delay(mono, sr)
    m = {'name': name or os.path.splitext(os.path.basename(path))[0],
         'path': path,
         'basic': basic_stats(y, sr),
         'activity_threshold_db': thresh,
         'activity_hi_p95_db': hi,
         'tail': tail,
         'delay_candidates': delays}
    m['space_tags'] = classify_space(m)
    return m

def diff_metrics(target, ref):
    out = {}
    keys = ['integrated_lufs','peak_dbfs','rms_dbfs','crest_db','side_mid_db','lr_corr']
    for k in keys:
        tv = target['basic'].get(k); rv = ref['basic'].get(k)
        out[k] = None if tv is None or rv is None else float(tv-rv)
    ttail = target['tail']['tail_to_body_db']; rtail = ref['tail']['tail_to_body_db']
    out['tail_to_body_db'] = None if ttail is None or rtail is None else float(ttail - rtail)
    trt = target['tail']['rt60_proxy_sec']; rrt = ref['tail']['rt60_proxy_sec']
    out['rt60_proxy_sec'] = None if trt is None or rrt is None else float(trt - rrt)
    # band deltas tail and body
    out['tail_minus_ref_tail_band_db'] = {}
    for k,v in target['tail']['tail_band_fraction_db'].items():
        rv=ref['tail']['tail_band_fraction_db'].get(k)
        out['tail_minus_ref_tail_band_db'][k] = None if v is None or rv is None else float(v-rv)
    return out

def make_chart(target, ref, out_prefix):
    labels=['low_120_300','body_300_1200','presence_2_5k','air_5_10k']
    x=np.arange(len(labels))
    fig, ax=plt.subplots(figsize=(10,5))
    ax.plot(x, [ref['tail']['tail_band_fraction_db'].get(k, np.nan) for k in labels], marker='o', label=ref['name'])
    ax.plot(x, [target['tail']['tail_band_fraction_db'].get(k, np.nan) for k in labels], marker='o', label=target['name'])
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=25, ha='right')
    ax.set_ylabel('Tail band fraction dB')
    ax.set_title('Vocal tail color comparison')
    ax.grid(True, alpha=0.3); ax.legend(); fig.tight_layout()
    path=f'{out_prefix}_vocal_tail_color.png'
    fig.savefig(path, dpi=160); plt.close(fig)
    return path

def run(ref_path, target_path, ref_name='reference_vocal', target_name='target_vocal', out_prefix='/mnt/data/vocal_space'):
    ref = analyze_file(ref_path, ref_name)
    target = analyze_file(target_path, target_name)
    diff = diff_metrics(target, ref)
    chart = make_chart(target, ref, out_prefix)
    result = {'reference': ref, 'target': target, 'target_minus_reference': diff, 'files': {'tail_color_png': chart}}
    json_path=f'{out_prefix}_metrics.json'
    with open(json_path,'w') as f: json.dump(result,f,indent=2)
    result['files']['metrics_json']=json_path
    print(json.dumps(result, indent=2)[:12000])
    return result

if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--ref', required=True, help='reference vocal stem')
    ap.add_argument('--target', required=True, help='target vocal stem')
    ap.add_argument('--ref-name', default='reference_vocal')
    ap.add_argument('--target-name', default='target_vocal')
    ap.add_argument('--out-prefix', default='/mnt/data/vocal_space')
    args=ap.parse_args()
    run(args.ref, args.target, args.ref_name, args.target_name, args.out_prefix)
