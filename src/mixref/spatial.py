"""Low-confidence delay candidates and vocal phrase-tail proxies.

These are descriptions of a rendered stem, never reverb plugin identification,
actual wet/dry percentages or measured room RT60.
"""
from __future__ import annotations
import numpy as np
from scipy import signal
from .audio import ANALYSIS_SR, EPS, db, mid_side, resample, ratio_db


def _rms_frames(x,sr,frame=.046,hop=.012):
    """RMS envelope on contiguous frames; short clips yield an empty series."""
    n=max(1,round(frame*sr)); h=max(1,round(hop*sr))
    if len(x)<n: return np.array([]),np.array([])
    frames=np.lib.stride_tricks.sliding_window_view(x,n)[::h]
    # Limit temporary allocation on long files.
    p=np.concatenate([np.mean(frames[i:i+512]**2,axis=1) for i in range(0,len(frames),512)])
    return (np.arange(len(p))*h+n/2)/sr,np.sqrt(p)


def delay_candidates(y):
    """Envelope autocorrelation candidates, also triggered by musical rhythms."""
    mid,_=mid_side(y); n=min(len(mid),90*ANALYSIS_SR); a=(len(mid)-n)//2
    z=resample(mid[a:a+n],ANALYSIS_SR,12000); t,env=_rms_frames(z,12000)
    if len(env)<10 or np.std(env)<1e-10: return []
    env=np.maximum(0,env-np.median(env)); env-=env.mean(); ac=signal.correlate(env,env,method='fft')[len(env)-1:]; ac/=max(ac[0],EPS)
    rate=1/(t[1]-t[0]); lo=max(1,int(np.ceil(.045*rate))); hi=min(len(ac)-1,int(.3*rate)); region=ac[lo:hi+1]
    if len(region)<3: return []
    peaks,props=signal.find_peaks(region,prominence=.01,distance=max(1,round(.025*rate)))
    return sorted([dict(delay_ms=float((p+lo)*1000/rate),strength=float(ac[p+lo]),prominence=float(prom),confidence='low') for p,prom in zip(peaks,props['prominences'])],key=lambda v:v['strength'],reverse=True)[:8]


def _fraction(z,sr):
    """Band shares in concatenated phrase/tail segments, via Welch PSD."""
    if len(z)<128 or not np.any(z): return dict.fromkeys(('120-300','300-1200','2-5k','5-10k'))
    f,p=signal.welch(z,fs=sr,nperseg=min(4096,len(z)))
    total=p[(f>=80)&(f<=12000)].sum()
    return {k:ratio_db(p[(f>=a)&(f<b)].sum(),total) for k,a,b in (('120-300',120,300),('300-1200',300,1200),('2-5k',2000,5000),('5-10k',5000,10000))}


def vocal_tails(y, original_sr):
    """Estimate phrase-tail level, color and decay slope using active intervals.

    Requires gaps with >=250ms of usable tail. A fit is kept only if its slope
    is negative and R² >= 0.5. No valid tail yields explicit missing values.
    """
    sr=24000; mid,_=mid_side(y); z=resample(mid,ANALYSIS_SR,sr); t,rms=_rms_frames(z,sr,.085,.021333)
    out={"interval_count":0,"usable_tail_count":0,"decay_fit_count":0,"tail_to_body_db":None,"rt60_proxy_sec":None,"tail_band_fraction_db":{},"body_band_fraction_db":{},"tail_minus_body_db":{},"confidence":"low"}
    if len(rms)<4 or not np.any(rms): return out
    level=db(rms**2); smooth=signal.medfilt(level,3); threshold=max(-120,float(np.percentile(level,95))-28)
    indices=np.flatnonzero(smooth>=threshold); intervals=[]
    for ix in np.split(indices,np.where(np.diff(indices)>1)[0]+1):
        if len(ix) and t[ix[-1]]-t[ix[0]]>=.18:
            a,b=float(t[ix[0]]),float(t[ix[-1]])
            if intervals and a-intervals[-1][1]<=.18: intervals[-1][1]=b
            else: intervals.append([a,b])
    out['interval_count']=len(intervals); bodies=[]; tails=[]; rt=[]
    for i,(a,b) in enumerate(intervals):
        next_start=intervals[i+1][0] if i+1<len(intervals) else len(z)/sr
        start=b+.05; end=min(b+1.8,next_start-.05,len(z)/sr)
        if end-start<.25: continue
        body=z[round(max(a,b-.65)*sr):round((b-.05)*sr)]; tail=z[round(start*sr):round(end*sr)]
        if len(body)<sr*.1 or len(tail)<sr*.25: continue
        bodies.append(body); tails.append(tail); keep=(t>=start)&(t<=end); tt=t[keep]; yy=smooth[keep]
        if len(yy)<8 or np.ptp(yy)<6: continue
        peak=np.argmax(yy); tt=tt[peak:]; yy=yy[peak:]; keep=yy>=yy[0]-25; tt=tt[keep]; yy=yy[keep]
        if len(yy)<6: continue
        slope,intercept=np.polyfit(tt,yy,1); fit=1-np.sum((yy-(tt*slope+intercept))**2)/max(np.sum((yy-yy.mean())**2),EPS)
        if slope<-3 and fit>=.5 and .15<=-60/slope<=6: rt.append(float(-60/slope))
    if tails:
        body=np.concatenate(bodies); tail=np.concatenate(tails); out['usable_tail_count']=len(tails); out['tail_to_body_db']=ratio_db(float(np.mean(tail**2)),float(np.mean(body**2)))
        a,b=_fraction(tail,sr),_fraction(body,sr)
        if original_sr<20000: a['5-10k']=b['5-10k']=None
        if original_sr<10000: a['2-5k']=b['2-5k']=None
        out.update(tail_band_fraction_db=a,body_band_fraction_db=b,tail_minus_body_db={k:a[k]-b[k] if a[k] is not None and b[k] is not None else None for k in a})
    out['decay_fit_count']=len(rt); out['rt60_proxy_sec']=float(np.median(rt)) if rt else None
    return out
