"""Audio I/O, finite numeric summaries, calibrated digital levels and resampling."""
from __future__ import annotations

import math
from pathlib import Path
import warnings
import numpy as np
import soundfile as sf
from scipy import signal
import pyloudnorm as pyln

EPS = 1e-30
ANALYSIS_SR = 48000
BANDS = (("20-40",20,40),("40-80",40,80),("80-120",80,120),("120-250",120,250),("250-500",250,500),("500-1k",500,1000),("1-2k",1000,2000),("2-4k",2000,4000),("4-8k",4000,8000),("8-16k",8000,16000))
STEREO_BANDS = (("20-120",20,120),("120-500",120,500),("500-2k",500,2000),("2-8k",2000,8000),("8-16k",8000,16000))


def db(power):
    """Convert power to dB with a numerical floor of -300 dB."""
    return 10 * np.log10(np.maximum(power, EPS))


def finite(value):
    """Convert undefined numbers to None rather than non-standard JSON NaN."""
    return float(value) if value is not None and np.isfinite(value) else None


def summary(values):
    """Robust distribution summary; empty or invalid data returns nulls."""
    v = np.asarray(values, dtype=float).ravel()
    v = v[np.isfinite(v)]
    return {k: float(x) for k, x in zip(("p10", "median", "p90", "p95"), np.percentile(v,[10,50,90,95]))} if len(v) else dict.fromkeys(("p10","median","p90","p95"))


def load(path: Path, region=None):
    """Read mono/stereo PCM or other libsndfile formats, retaining original gain."""
    with sf.SoundFile(str(path)) as f:
        sr, channels, frames = f.samplerate, f.channels, len(f)
        if channels not in (1,2) or sr < 8000 or frames == 0:
            raise ValueError(f"{path}: requires nonempty mono/stereo audio at >=8 kHz")
        start, end = (0, frames) if region is None else (round(region[0]*sr), round(region[1]*sr))
        if not 0 <= start < end <= frames:
            raise ValueError(f"{path}: region {region} exceeds {frames/sr:.3f}s duration")
        f.seek(start)
        y = f.read(end-start, dtype="float32", always_2d=True)
    if not np.isfinite(y).all():
        raise ValueError(f"{path}: non-finite audio samples")
    return y, sr


def resample(y, sr, target=ANALYSIS_SR):
    """Polyphase resampling along time, with a rational sample-rate ratio."""
    if sr == target:
        return y
    g = math.gcd(sr, target)
    return signal.resample_poly(y, target//g, sr//g, axis=0).astype(np.float32, copy=False)


def loudness(y, sr, lra=False):
    """Measure native-channel BS.1770 loudness; LRA from pyloudnorm when valid."""
    if len(y) < math.ceil(0.4*sr) or not np.any(y):
        return None, None
    meter = pyln.Meter(sr)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        integrated = finite(meter.integrated_loudness(y))
        spread = finite(meter.loudness_range(y)) if lra and len(y) >= 3*sr and integrated is not None else None
    return integrated, spread


def true_peak(y, sr):
    """Approximate intersample peak via 4x polyphase interpolation, bounded memory.

    Includes overlapping margins to reduce filter-boundary effects. Not a
    certified BS.1770 true-peak meter; sample peak is always a lower bound.
    """
    peak = float(np.max(np.abs(y)))
    step, margin = max(1, sr*2), 64
    for a in range(0,len(y),step):
        b = min(a+step,len(y)); lo=max(0,a-margin); hi=min(len(y),b+margin)
        up = signal.resample_poly(y[lo:hi],4,1,axis=0)
        peak = max(peak,float(np.max(np.abs(up[(a-lo)*4:(b-lo)*4]))))
    return float(db(peak**2))


def mid_side(y):
    """Return mid, side; mono has no side signal."""
    if y.shape[1] == 1:
        return y[:,0], np.zeros(len(y),dtype=y.dtype)
    return (y[:,0]+y[:,1])*0.5,(y[:,0]-y[:,1])*0.5


def power_mean(x):
    """Mean squared samples in double precision without float64 audio copies."""
    return float(np.mean(np.square(x),dtype=np.float64))


def ratio_db(a,b):
    """A ratio in dB, undefined when the denominator has no measurable energy."""
    return float(db(a/b)) if b > EPS else None
