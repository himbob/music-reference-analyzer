"""Shared Welch spectra for channel energy, mid/side width and stem overlap.

Unlike the older full-mix FFT, channel energy never disappears on mono fold-down.
The 48 kHz analysis grid preserves the requested 16 kHz upper band for suitable inputs.
"""
from __future__ import annotations
import numpy as np
from scipy import signal
from .audio import ANALYSIS_SR, BANDS, STEREO_BANDS, EPS, db, ratio_db, mid_side


def _psd(z):
    """One-sided power density from a bounded block, on a fixed 8192-point grid."""
    n=min(8192,len(z)); f,p=signal.welch(z,fs=ANALYSIS_SR,nperseg=n,nfft=8192,noverlap=n//2,detrend='constant',axis=0,scaling='density')
    return f,p*(f[1]-f[0])


def analyze(y, original_sr, gain_db, passage_start, passage_duration):
    """Compute whole/passage band power, frequency stereo and half-second band frames.

    The half-second grid starts at the exported file's first sample. Values are
    time-weighted across blocks, including a partial final block.
    """
    sr=ANALYSIS_SR; hop=sr//2; upper=min(16000,original_sr/2); valid=[hi<=upper for _,lo,hi in BANDS]
    total=None; loud=None; full_weight=0; loud_weight=0; frames=[]
    for i in range(0,len(y),hop):
        z=y[i:i+hop]; m,s=mid_side(z); f,p=_psd(np.column_stack((m,s)))
        # mid^2+side^2 = mean L/R power (also holds for mono).
        if total is None:
            total=np.zeros_like(p,dtype=np.float64); loud=np.zeros_like(p,dtype=np.float64)
        total+=p*len(z); full_weight+=len(z)
        a=max(i,round(passage_start*sr)); b=min(i+len(z),round((passage_start+passage_duration)*sr))
        if b>a:
            if a==i and b==i+len(z): q=p
            else:
                mm,ss=mid_side(y[a:b]); _,q=_psd(np.column_stack((mm,ss)))
            loud+=q*(b-a); loud_weight+=b-a
        energy=p.sum(axis=1)
        frames.append([float(energy[(f>=lo)&(f<hi)].sum()) if ok else None for (_,lo,hi),ok in zip(BANDS,valid)])
    total/=full_weight; loud=loud/loud_weight if loud_weight else total.copy()

    def describe(p):
        energy=p.sum(axis=1); selected=(f>=20)&(f<upper); norm=float(energy[selected].sum()); band={}; matched={}
        for (key,lo,hi),ok in zip(BANDS,valid):
            power=float(energy[(f>=lo)&(f<hi)].sum())
            band[key]=ratio_db(power,norm) if ok else None
            matched[key]=float(db(power)+gain_db) if ok and gain_db is not None and power>EPS else None
        z=energy[selected]; ff=f[selected]
        centroid=float(np.sum(ff*z)/norm) if norm>EPS else None
        def roll(q): return float(ff[min(len(ff)-1,np.searchsorted(np.cumsum(z),norm*q))]) if norm>EPS else None
        widths={}; fold={}
        for key,lo,hi in STEREO_BANDS:
            mm,ss=p[(f>=lo)&(f<hi)].sum(axis=0)
            widths[key]=ratio_db(ss,mm) if hi<=upper and y.shape[1]==2 else None
            fold[key]=ratio_db(mm,mm+ss) if hi<=upper else None
        # Log-frequency display, ~1/12 octave. Density mean, not band energy.
        edges=np.geomspace(20,16000,117); curve=[]
        for a,b in zip(edges[:-1],edges[1:]):
            sel=(f>=a)&(f<b); val=float(np.mean(energy[sel]))/(f[1]-f[0]) if np.any(sel) else None
            curve.append(float(db(val)+gain_db) if val is not None and gain_db is not None and b<=upper and val>EPS else None)
        return {"band_fraction_db":band,"matched_band_power_dbfs":matched,"centroid_hz":centroid,"rolloff85_hz":roll(.85),"rolloff95_hz":roll(.95),"band_side_mid_db":widths,"band_mono_fold_db":fold,"curve_hz":np.sqrt(edges[:-1]*edges[1:]).tolist(),"curve_matched_dbfs_per_hz":curve}
    return {"upper_hz":upper,"full":describe(total),"max_rms_passage":describe(loud),"band_frame_power":frames,"frame_seconds":0.5}
