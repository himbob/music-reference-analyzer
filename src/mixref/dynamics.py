"""Original-level dynamics and time-dependent stereo metrics, based on review.py."""
from __future__ import annotations
import numpy as np
from scipy import signal
from .audio import db, EPS, summary, power_mean, ratio_db, mid_side, resample


def blocks(y, sr, seconds=0.1):
    """Compute non-overlapping block statistics including a partial last block."""
    hop=max(1,round(sr*seconds)); rows=[]
    for start in range(0,len(y),hop):
        z=y[start:start+hop]; mid,side=mid_side(z)
        rows.append((start/sr,len(z),power_mean(z),power_mean(mid),power_mean(side),power_mean(z[:,0]),power_mean(z[:,-1]),float(np.max(np.abs(z)))**2))
    return np.asarray(rows,dtype=float)


def rolling_power(power, weights, count):
    """Sample-weighted rolling mean; no fabricated long window on short clips."""
    if len(power)<count:
        return np.array([])
    kernel=np.ones(count)
    return np.convolve(power*weights,kernel,'valid')/np.convolve(weights,kernel,'valid')


def stereo(y,sr):
    """Global width, mono fold-down loss, balance and bounded L/R lag candidate."""
    mid,side=mid_side(y); pm,ps=power_mean(mid),power_mean(side); p=power_mean(y)
    mono=y.shape[1]==1
    l,r=y[:,0],y[:,-1]
    corr=None if mono or np.std(l)<1e-12 or np.std(r)<1e-12 else float(np.corrcoef(l,r)[0,1])
    lag=None; strength=None
    if corr is not None:
        n=min(len(y),sr*30); a=(len(y)-n)//2
        z=resample(y[a:a+n],sr,12000); l=z[:,0]-z[:,0].mean(); r=z[:,1]-z[:,1].mean()
        denom=np.sqrt(np.sum(l*l,dtype=np.float64)*np.sum(r*r,dtype=np.float64))
        if denom>EPS:
            c=signal.correlate(l,r,method='fft'); center=len(r)-1; span=min(600,center)
            region=c[center-span:center+span+1]; i=int(np.argmax(region))
            lag=(i-span)/12; strength=float(region[i]/denom)
    return {"side_mid_db":ratio_db(ps,pm) if not mono else None,"lr_correlation":corr,"mono_fold_loss_db":ratio_db(pm,p),"right_left_db":ratio_db(power_mean(r),power_mean(l)) if not mono else None,"lr_lag_candidate_ms":lag,"lr_lag_strength":strength}


def analyze(y,sr,gain_db):
    """Generate original and loudness-matched RMS movement and local stereo data."""
    b=blocks(y,sr); p=b[:,2]; weights=b[:,1]; levels=db(p); dyn={}
    complete=weights>=round(sr*.1); pfull=p[complete]; wfull=weights[complete]
    for sec in (0.4,1,3,10,30):
        r=rolling_power(pfull,wfull,round(sec*10)) if len(y)>=round(sr*sec) else np.array([])
        vals=db(r); active=vals[vals>=max(-120,np.percentile(vals,95)-30)] if len(vals) else []
        all_stats,act_stats=summary(vals),summary(active)
        def spread(s): return s['p95']-s['p10'] if s['p95'] is not None else None
        dyn[str(sec)]={"all":all_stats,"active":act_stats,"all_range_db":spread(all_stats),"active_range_db":spread(act_stats),"window_count":len(vals)}
    rows=[]; threshold=max(-120,float(np.percentile(levels,95))-30)
    for i in range(0,len(b),5):
        z=b[i:i+5]; w=z[:,1]; avg=np.average(z[:,2:7],axis=0,weights=w); p0,pm,ps,pl,pr=avg
        active=bool(db(p0)>=threshold and p0>EPS)
        rms=float(db(p0)); rows.append({"t":float(z[0,0]),"duration":float(w.sum()/sr),"rms_dbfs":rms,"matched_rms_dbfs":rms+gain_db if gain_db is not None else None,"side_mid_db":ratio_db(ps,pm) if y.shape[1]==2 else None,"mono_fold_loss_db":ratio_db(pm,p0),"right_left_db":ratio_db(pr,pl) if y.shape[1]==2 else None,"energy_correlation_proxy":float((pm-ps)/(pm+ps)) if pm+ps>EPS and y.shape[1]==2 else None,"crest_db":float(db(z[:,7].max()/p0)) if p0>EPS else None,"active":active})
    local=[r for r in rows if r['active']]
    def series(k): return [r[k] for r in local if r[k] is not None]
    cor=series('energy_correlation_proxy')
    st={k:summary(series(k)) for k in ('side_mid_db','mono_fold_loss_db','right_left_db','crest_db')}
    st['negative_corr_windows_pct']=100*float(np.mean(np.asarray(cor)<0)) if cor else None
    # Loudest passage is explicitly max stereo RMS, not maximum integrated LUFS.
    count=300; roll=rolling_power(pfull,wfull,count) if len(y)>=30*sr else np.array([])
    start=float(b[int(np.argmax(roll)),0]) if len(roll) else 0.0
    return {"ranges":dyn,"local":st,"activity_threshold_dbfs":threshold,"active_fraction":sum(r['duration'] for r in local)/(len(y)/sr),"timeline":rows,"max_rms_passage_start":start,"max_rms_passage_duration":min(30.,len(y)/sr-start)}
