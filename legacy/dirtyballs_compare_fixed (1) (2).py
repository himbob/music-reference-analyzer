import os, json, warnings
import numpy as np
import soundfile as sf
import pyloudnorm as pyln
import matplotlib.pyplot as plt

bands = [('20-40',20,40),('40-80',40,80),('80-120',80,120),('120-250',120,250),('250-500',250,500),('500-1k',500,1000),('1-2k',1000,2000),('2-4k',2000,4000),('4-8k',4000,8000),('8-16k',8000,16000)]

def db10(x): return 10*np.log10(np.maximum(x, 1e-30))
def read_audio(path):
    y, sr = sf.read(path, always_2d=True)
    if not np.issubdtype(y.dtype, np.floating):
        y = y.astype(np.float64)
    return y, sr

def integrated_lufs(y, sr):
    meter = pyln.Meter(sr)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return float(meter.integrated_loudness(y))

def window_lufs(y, sr, start, dur=30.0):
    a = int(start*sr); b = min(len(y), int((start+dur)*sr))
    if b-a < sr: return None
    meter = pyln.Meter(sr)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return float(meter.integrated_loudness(y[a:b]))
    except Exception:
        return None

def loudest_window(y, sr, dur=30.0, step=1.0):
    n = len(y); w = int(dur*sr); s = int(step*sr)
    if n <= w: return 0.0, integrated_lufs(y, sr)
    starts = np.arange(0, n-w+1, s)
    mono = y.mean(axis=1); sq = mono**2
    c = np.concatenate([[0], np.cumsum(sq)])
    rms_power = (c[starts+w]-c[starts])/w
    top_idx = np.argsort(rms_power)[-25:]
    best_start, best_lufs = 0, -999
    for idx in top_idx:
        st = starts[idx]/sr
        l = window_lufs(y, sr, st, dur)
        if l is not None and l > best_lufs:
            best_start, best_lufs = st, l
    return float(best_start), float(best_lufs)

def rms30_stats(y, sr, dur=30.0, step=1.0):
    mono = y.mean(axis=1); w=int(dur*sr); s=int(step*sr); n=len(mono)
    if n<=w:
        r=20*np.log10(np.sqrt(np.mean(mono**2))+1e-30)
        return float(0), float(r), float(r), [float(r)]
    starts=np.arange(0,n-w+1,s); sq=mono**2
    c=np.concatenate([[0],np.cumsum(sq)])
    powers=(c[starts+w]-c[starts])/w
    vals=20*np.log10(np.sqrt(np.maximum(powers,1e-30)))
    p95=float(np.percentile(vals,95)); p10=float(np.percentile(vals,10))
    return float(p95-p10), p95, p10, vals.tolist()

def band_fractions(y, sr, start=None, dur=None):
    if start is not None:
        a=int(start*sr); b=min(len(y), int((start+dur)*sr)); y=y[a:b]
    mono = y.mean(axis=1).astype(np.float64); mono = mono - np.mean(mono)
    win = np.hanning(len(mono)); x = mono * win
    spec = np.fft.rfft(x); power = (np.abs(spec)**2)
    freqs = np.fft.rfftfreq(len(x), 1/sr)
    vals = {}; total = 0.0; raw=[]
    for label, lo, hi in bands:
        mask = (freqs >= lo) & (freqs < hi)
        p = float(power[mask].sum()); raw.append((label,p)); total += p
    for label,p in raw:
        vals[label] = float(db10(p/total)) if total>0 else -999
    return vals

def spectral_summary(y, sr, start=None, dur=None):
    if start is not None:
        a=int(start*sr); b=min(len(y), int((start+dur)*sr)); y=y[a:b]
    mono=y.mean(axis=1).astype(np.float64); mono=mono-np.mean(mono)
    win=np.hanning(len(mono)); x=mono*win
    spec=np.abs(np.fft.rfft(x))**2; freqs=np.fft.rfftfreq(len(x),1/sr)
    mask=(freqs>=20)&(freqs<=16000); freqs=freqs[mask]; spec=spec[mask]
    total=spec.sum()+1e-30
    centroid=float((freqs*spec).sum()/total); c=np.cumsum(spec)/total
    roll85=float(freqs[np.searchsorted(c,0.85)]); roll95=float(freqs[np.searchsorted(c,0.95)])
    return {'centroid':centroid,'rolloff85':roll85,'rolloff95':roll95}

def stereo_stats(y):
    if y.shape[1] == 1: return {'side_mid_db': -999.0, 'lr_corr': 1.0}
    L=y[:,0]; R=y[:,1]; mid=(L+R)/2; side=(L-R)/2
    side_mid=20*np.log10((np.sqrt(np.mean(side**2))+1e-30)/(np.sqrt(np.mean(mid**2))+1e-30))
    corr=float(np.corrcoef(L,R)[0,1]) if np.std(L)>1e-12 and np.std(R)>1e-12 else 1.0
    return {'side_mid_db':float(side_mid), 'lr_corr':corr}

def analyze(name,path):
    y,sr=read_audio(path)
    duration=len(y)/sr
    peak=float(20*np.log10(np.max(np.abs(y))+1e-30))
    rms=float(20*np.log10(np.sqrt(np.mean(y**2))+1e-30))
    crest=peak-rms
    lufs=integrated_lufs(y,sr)
    lw_start,lw_lufs=loudest_window(y,sr,30,1)
    rrange,p95,p10,_=rms30_stats(y,sr,30,1)
    st=stereo_stats(y)
    return {'sr':sr,'duration':duration,'integrated_lufs':lufs,'loudest30_start':lw_start,'loudest30_lufs':lw_lufs,'peak_dbfs':peak,'rms_dbfs':rms,'crest_db':crest,**st,'rms30_range':rrange,'rms30_p95':p95,'rms30_p10':p10,'bands_full':band_fractions(y,sr),'bands_loudest30':band_fractions(y,sr,lw_start,30),'spec_full':spectral_summary(y,sr),'spec_loudest30':spectral_summary(y,sr,lw_start,30)}


import argparse

BASELINES = {
    'DirtyBalls17':'/mnt/data/DirtyBalls17_50Hz_650Hz.wav',
    'DirtyBalls18':'/mnt/data/DirtyBalls18.wav',
    'DirtyBalls19':'/mnt/data/DirtyBalls19.wav',
    'DirtyBalls20_NoVintageComp':'/mnt/data/DirtyBalls20_NoVintageComp.wav',
    'KALEO_ref':'/mnt/data/01-02 Way down We Go.wav'
}

def run(target_path, target_name=None, out_prefix=None, baseline_json='/mnt/data/audio_metrics20.json'):
    target_path = os.path.abspath(target_path)
    if target_name is None:
        target_name = os.path.splitext(os.path.basename(target_path))[0]
    if out_prefix is None:
        safe=''.join(c if c.isalnum() or c in ('_','-') else '_' for c in target_name)
        out_prefix = f'/mnt/data/{safe}'
    try:
        results=json.load(open(baseline_json))
    except Exception:
        results={}
        for name,path in BASELINES.items():
            if os.path.exists(path):
                results[name]=analyze(name,path)
    results[target_name]=analyze(target_name,target_path)
    if 'KALEO_ref' not in results and os.path.exists(BASELINES['KALEO_ref']):
        results['KALEO_ref']=analyze('KALEO_ref',BASELINES['KALEO_ref'])
    if 'KALEO_ref' in results:
        for region in ['bands_full','bands_loudest30']:
            results[f'Diff_{target_name}_minus_KALEO_{region}']={k:results[target_name][region][k]-results['KALEO_ref'][region][k] for k,_,_ in bands}
    if 'DirtyBalls20_NoVintageComp' in results and target_name != 'DirtyBalls20_NoVintageComp':
        for region in ['bands_full','bands_loudest30']:
            results[f'Diff_{target_name}_minus_DB20_{region}']={k:results[target_name][region][k]-results['DirtyBalls20_NoVintageComp'][region][k] for k,_,_ in bands}

    metrics_path=f'{out_prefix}_metrics.json'
    with open(metrics_path,'w') as f: json.dump(results,f,indent=2)

    labels=[b[0] for b in bands]; idx=np.arange(len(labels))
    fig, ax=plt.subplots(figsize=(12,5))
    names=[n for n in ['DirtyBalls17','DirtyBalls18','DirtyBalls19','DirtyBalls20_NoVintageComp',target_name,'KALEO_ref'] if n in results]
    for name in names:
        vals=[results[name]['bands_loudest30'][lab] for lab in labels]
        ax.plot(idx, vals, marker='o', label=name)
    ax.set_xticks(idx); ax.set_xticklabels(labels, rotation=35, ha='right')
    ax.set_ylabel('Band energy fraction (dB, louder section)')
    ax.set_title(f'{target_name} vs KALEO: loudest 30 sec band balance')
    ax.grid(True, alpha=0.3); ax.legend(); fig.tight_layout()
    bands_png=f'{out_prefix}_vs_kaleo_bands.png'
    fig.savefig(bands_png, dpi=160)
    plt.close(fig)

    chart_paths=dict(BASELINES)
    chart_paths[target_name]=target_path
    fig, ax=plt.subplots(figsize=(12,5))
    for name,path in chart_paths.items():
        if not os.path.exists(path):
            continue
        y,sr=read_audio(path); mono=y.mean(axis=1); w=int(30*sr); s=int(1*sr)
        if len(mono) <= w:
            continue
        starts=np.arange(0,len(mono)-w+1,s); sq=mono**2; c=np.concatenate([[0],np.cumsum(sq)])
        vals=20*np.log10(np.sqrt(np.maximum((c[starts+w]-c[starts])/w,1e-30)))
        ax.plot(starts/sr, vals, label=name)
    ax.set_xlabel('Time (sec)'); ax.set_ylabel('30 sec RMS dBFS')
    ax.set_title('30-second loudness movement / density')
    ax.grid(True, alpha=0.3); ax.legend(); fig.tight_layout()
    loud_png=f'{out_prefix}_kaleo_loudness_curve.png'
    fig.savefig(loud_png, dpi=160)
    plt.close(fig)

    summary={'target':results[target_name], 'KALEO_ref':results.get('KALEO_ref'),
             'diff_target_minus_kaleo_loudest30':results.get(f'Diff_{target_name}_minus_KALEO_bands_loudest30'),
             'diff_target_minus_DB20_loudest30':results.get(f'Diff_{target_name}_minus_DB20_bands_loudest30'),
             'files': {'metrics_json': metrics_path, 'bands_png': bands_png, 'loudness_png': loud_png}}
    print(json.dumps(summary, indent=2)[:8000])
    return summary

if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('target_path')
    ap.add_argument('--name', default=None)
    ap.add_argument('--out-prefix', default=None)
    args=ap.parse_args()
    run(args.target_path, args.name, args.out_prefix)
