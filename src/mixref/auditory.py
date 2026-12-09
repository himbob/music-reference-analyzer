"""Auditory-band texture and modulation proxies adapted from the supplied scripts."""
from __future__ import annotations
import numpy as np
from scipy import signal, fft
from .audio import ANALYSIS_SR, EPS, db, summary, mid_side


def erb_bank(f):
    """Area-normalized, triangular 32-band ERB-spaced analysis bank (30–15 kHz)."""
    scale=lambda x:21.4*np.log10(1+.00437*x)
    inv=lambda x:(10**(x/21.4)-1)/.00437
    edges=inv(np.linspace(scale(30),scale(15000),34)); centers=edges[1:-1]
    bank=np.array([np.maximum(0,np.minimum((f-a)/(b-a),(c-f)/(c-b))) for a,b,c in zip(edges,edges[1:],edges[2:])])
    return (bank/np.maximum(bank.sum(axis=1,keepdims=True),EPS)).astype(np.float32),centers


def analyze(y, original_sr):
    """Measure mid-channel texture using contiguous active frames, not stitched gaps.

    Deliberately skip lower-bandwidth recordings rather than fabricate air or
    compare ERB distributions with different frequency support.
    """
    if original_sr<32000:
        return {"status":"unavailable","reason":"Native sample rate below 32 kHz"}
    sr=ANALYSIS_SR; n=3072; hop=1536; mid,side=mid_side(y)
    if len(mid)<n or not np.any(mid):
        return {"status":"unavailable","reason":"Insufficient nonzero mid audio"}
    f=fft.rfftfreq(n,1/sr); bank,centers=erb_bank(f); win=np.hanning(n).astype(np.float32)
    fm=np.lib.stride_tricks.sliding_window_view(mid,n)[::hop]; fs=np.lib.stride_tricks.sliding_window_view(side,n)[::hop]
    energies=[]; totals=[]; centroid=[]; amp_centroid=[]; flat=[]; contrast=[]; spatial=[]; flux=[]; previous=None
    for a in range(0,len(fm),256):
        mag=np.abs(fft.rfft(fm[a:a+256]*win,axis=1)); p=mag**2; ps=np.abs(fft.rfft(fs[a:a+256]*win,axis=1))**2
        e=p@bank.T; energies.append(e); totals.append(p.sum(axis=1)); centroid.append((p@f)/np.maximum(p.sum(axis=1),EPS)); amp_centroid.append((mag@f)/np.maximum(mag.sum(axis=1),EPS))
        sub=p[:,(f>=80)&(f<=14000)]; flat.append(np.exp(np.log(np.maximum(sub,EPS)).mean(axis=1))/np.maximum(sub.mean(axis=1),EPS))
        log=db(p); ct=[]
        for lo,hi in ((80,160),(160,320),(320,640),(640,1280),(1280,2560),(2560,5120),(5120,10240)):
            z=log[:,(f>=lo)&(f<hi)]; ct.append(np.percentile(z,90,axis=1)-np.percentile(z,10,axis=1))
        contrast.append(np.median(ct,axis=0)); spatial.append(np.column_stack([db(ps[:,(f>=lo)&(f<hi)].sum(axis=1)/np.maximum(p[:,(f>=lo)&(f<hi)].sum(axis=1),EPS)) for lo,hi in ((150,1000),(1000,4000),(4000,14000))]))
        # Positive spectral flux includes chunk boundary, but not silence gaps.
        prior=log[0:1] if previous is None else previous
        flux.append(np.maximum(np.diff(np.concatenate((prior,log),axis=0),axis=0),0).mean(axis=1)); previous=log[-1:]
    e=np.concatenate(energies); total=e.sum(axis=1); power=np.concatenate(totals)
    active=(power>EPS)&(power>=np.percentile(power,95)*1e-3)
    if not np.any(active): return {"status":"unavailable","reason":"No active mid frames"}
    d=e/np.maximum(total[:,None],EPS); valid=active[:-1]&active[1:]; a,b=d[:-1][valid],d[1:][valid]
    def ratio(lo,hi,low,high):
        p=e[:,(centers>=lo)&(centers<hi)].sum(axis=1); q=e[:,(centers>=low)&(centers<high)].sum(axis=1)
        return summary(db(p[active]/np.maximum(q[active],EPS)))
    def active_summary(seq): return summary(np.concatenate(seq)[active])
    spatial=np.concatenate(spatial); onset=np.concatenate(flux)
    output={"status":"ok","active_frames":int(active.sum()),"erb_centers_hz":centers.tolist(),"erb_distribution":(e[active].sum(axis=0)/max(total[active].sum(),EPS)).tolist(),"entropy":summary(-(d[active]*np.log2(np.maximum(d[active],EPS))).sum(axis=1)/5),"occupancy":summary((d[active]>.01).mean(axis=1)),"stability":summary((a*b).sum(axis=1)/np.maximum(np.sqrt((a*a).sum(axis=1)*(b*b).sum(axis=1)),EPS)),"positive_erb_flux":summary(np.sqrt(np.mean(np.maximum(np.diff(db(e),axis=0)[valid],0)**2,axis=1))),"onset_positive_flux":summary(onset[1:][valid]),"crowding_500_db":ratio(400,650,180,400),"forwardness_db":ratio(1500,4000,200,1000),"presence_db":ratio(1800,3200,700,1500),"air_db":ratio(7000,14000,1000,4000),"power_centroid_hz":active_summary(centroid),"amplitude_centroid_hz":active_summary(amp_centroid),"flatness":active_summary(flat),"spectral_contrast_db":active_summary(contrast),"spatial_side_mid_db":{k:summary(spatial[active,i]) if y.shape[1]==2 else summary([]) for i,k in enumerate(("150-1000","1000-4000","4000-14000"))}}
    # 500 Hz RMS envelope; 30–150 Hz fast modulation is a proxy, not certified roughness.
    weights=[]; mods=[]; slow=[]
    for lo,hi in ((80,160),(160,320),(320,640),(640,1280),(1280,2560),(2560,5120),(5120,10240)):
        z=signal.sosfilt(signal.butter(3,[lo,hi],fs=sr,btype='bandpass',output='sos'),mid)
        block=sr//500; env=np.sqrt(np.mean(z[:len(z)//block*block].reshape(-1,block)**2,axis=1)); weights.append(float(np.mean(z*z)))
        k=min(1000,len(env)); mf,mp=signal.welch(env,fs=500,nperseg=k,noverlap=k//2)
        denom=mp[(mf>=.5)&(mf<=150)].sum(); mods.append(float(mp[(mf>=30)&(mf<=150)].sum()/max(denom,EPS))); slow.append(float(mp[(mf>=.5)&(mf<=8)].sum()/max(denom,EPS)))
    output['fast_modulation_proxy']=float(np.average(mods,weights=weights)) if sum(weights)>EPS else None
    output['slow_modulation_proxy']=float(np.average(slow,weights=weights)) if sum(weights)>EPS else None
    output['fast_modulation_per_band']=mods
    return output
