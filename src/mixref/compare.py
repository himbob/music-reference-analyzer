"""Comparisons, inter-stem overlap and evidence-linked listening suggestions."""
from __future__ import annotations
from itertools import combinations
import numpy as np
from .audio import BANDS, EPS, summary


def delta(a,b):
    """Target minus reference, absent for incomparable or missing values."""
    return a-b if isinstance(a,(int,float)) and isinstance(b,(int,float)) else None


def _numbers(a,b,prefix='',rows=None):
    """Flatten shared scalar metric paths; exclude counts, flags and large arrays."""
    if rows is None: rows=[]
    if isinstance(a,dict) and isinstance(b,dict):
        for k in a.keys() & b.keys():
            if k in ('status','confidence','silent','sample_rate','channels','active_frames','interval_count','usable_tail_count','decay_fit_count','window_count','samples_at_or_above_full_scale','max_rms_passage_start','max_rms_passage_duration','duration_sec','level_match_gain_db'): continue
            _numbers(a[k],b[k],f'{prefix}.{k}' if prefix else k,rows)
    elif (a is None or isinstance(a,(int,float)) and not isinstance(a,bool)) and (b is None or isinstance(b,(int,float)) and not isinstance(b,bool)):
        rows.append({'metric':prefix,'target':a,'reference':b,'delta':delta(a,b)})
    return rows


def compare_files(target,reference):
    """Independent loudness-matched spectral power plus original-level metrics.

    Relative spectral fractions/centroids are not subtracted if frequency
    coverage differs. Native mono/stereo loudness convention is disclosed.
    """
    a=target['metrics']; b=reference['metrics']; same=a['spectral']['upper_hz']==b['spectral']['upper_hz']; rows=[]
    for key in ('basic','stereo','auditory','vocal_space'):
        if key in a and key in b: _numbers(a[key],b[key],key,rows)
    for key in ('ranges','local','active_fraction'):
        _numbers(a['dynamics'][key],b['dynamics'][key],f'dynamics.{key}',rows)
    for region in ('full','max_rms_passage'):
        x=a['spectral'][region]; y=b['spectral'][region]
        for k in ('band_fraction_db','matched_band_power_dbfs','centroid_hz','rolloff85_hz','rolloff95_hz','band_side_mid_db','band_mono_fold_db'):
            if same or k not in ('band_fraction_db','centroid_hz','rolloff85_hz','rolloff95_hz'):
                _numbers(x[k],y[k],f'spectral.{region}.{k}',rows)
    if 'psychoacoustic' in a and 'psychoacoustic' in b:
        if a['psychoacoustic'].get('summary') and b['psychoacoustic'].get('summary'):
            _numbers(a['psychoacoustic']['summary'],b['psychoacoustic']['summary'],'psychoacoustic.summary',rows)
    notes=[]
    if not same: notes.append('Unequal native frequency coverage: spectral fractions and centroid/rolloff differences withheld.')
    if a['basic']['channels']!=b['basic']['channels']: notes.append('Channel layout differs; native LUFS depends on channel count and pan law. Compare RMS and listen as well.')
    if a['basic']['silent'] or b['basic']['silent']: notes.append('Silent input: relative/texture comparisons may be unavailable; floor values are not physical levels.')
    if any(x['basic']['integrated_lufs'] is None for x in (a,b)): notes.append('LUFS unavailable for at least one file; matched absolute spectra withheld for that file.')
    return {'metrics':sorted(rows,key=lambda r:r['metric']),'notes':notes}


def balance(song):
    """RMS and LUFS offsets relative to the mix; not additive contributions."""
    m=song['mix']['metrics']['basic']; out={}
    for role,entry in song['stems'].items():
        s=entry['metrics']['basic']; out[role]={'rms_relative_mix_db':delta(s['rms_dbfs'],m['rms_dbfs']) if not(s['silent'] or m['silent']) else None,'lufs_relative_mix_lu':delta(s['integrated_lufs'],m['integrated_lufs']),'channels':s['channels']}
    return out


def overlap(song,aligned):
    """Same-song coactivity and spectral overlap proxy on 0.5-second frames.

    Each stem is active relative to its own 95th-percentile band energy minus
    30 dB. On coactive frames, overlap is sum(min(normalized A,normalized B)).
    The per-band weighted mean of those minima sums to the overlap coefficient.
    No claim of psychoacoustic masking threshold, audibility or causal conflict.
    """
    if not aligned: return {'status':'unavailable','reason':'Alignment was not confirmed','pairs':[]}
    entries=song['stems']; mix_duration=song['mix']['metrics']['basic']['duration_sec']; pairs=[]; skipped=[]
    # Tolerance is intentionally tight; files must have a common start and end.
    good={}
    for k,e in entries.items():
        m=e['metrics']; dur=m['basic']['duration_sec']
        if abs(dur-mix_duration)>.05: skipped.append(f'{k}: duration differs from mix by >50 ms'); continue
        good[k]=np.array(m['spectral']['band_frame_power'],dtype=float)
    for (ka,a),(kb,b) in combinations(sorted(good.items()),2):
        n=min(len(a),len(b)); a=a[:n]; b=b[:n]
        valid=np.isfinite(a).all(axis=0)&np.isfinite(b).all(axis=0)
        if not np.any(valid): skipped.append(f'{ka}/{kb}: no common frequency coverage'); continue
        a=a[:,valid]; b=b[:,valid]; pa=a.sum(axis=1); pb=b.sum(axis=1)
        aa=(pa>1e-12)&(pa>=np.percentile(pa,95)*.001); bb=(pb>1e-12)&(pb>=np.percentile(pb,95)*.001); both=aa&bb
        keys=[x[0] for x,ok in zip(BANDS,valid) if ok]; w=np.array([]); by={}; competition={}
        if np.any(both):
            x=a[both]; y=b[both]; da=x/pa[both,None]; db_=y/pb[both,None]; v=np.minimum(da,db_); w=v.sum(axis=1)
            by={k:float(v[:,i].mean()) for i,k in enumerate(keys)}
            # Raw level difference where both stems have measurable band energy.
            for i,k in enumerate(keys):
                select=(x[:,i]>1e-12)&(y[:,i]>1e-12)
                competition[k]=float(np.median(10*np.log10(x[select,i]/y[select,i]))) if np.any(select) else None
        pairs.append({'roles':[ka,kb],'coactive_fraction':float(both.mean()),'overlap':summary(w),'overlap_by_band':by,'median_raw_band_a_minus_b_db':competition,'coactive_frames':int(both.sum()),'frame_count':n})
    return {'status':'ok' if pairs else 'unavailable','pairs':pairs,'skipped':skipped,'reason':None if pairs else 'At least two compatible, aligned stems required'}


def observations(comparison,scope='Full mix'):
    """Rule-based audition prompts, explicitly not prescribed EQ or compressor values."""
    results=[]
    for row in comparison['metrics']:
        k=row['metric']; d=row['delta']
        if d is None: continue
        if k.startswith('spectral.full.matched_band_power_dbfs.') and abs(d)>=3:
            band=k.rsplit('.',1)[1]; direction='more' if d>0 else 'less'
            results.append(dict(scope=scope,metric=k,delta=d,priority=abs(d),message=f'{band} Hz has {abs(d):.1f} dB {direction} matched energy. Audition that band and check contributing stems; this is not an EQ gain prescription.'))
        elif k=='stereo.mono_fold_loss_db' and d<=-2:
            results.append(dict(scope=scope,metric=k,delta=d,priority=abs(d)+1,message=f'Mono fold-down loses {abs(d):.1f} dB more energy than the reference. Check phase and stereo widening in mono.'))
        elif k=='dynamics.ranges.3.active_range_db' and abs(d)>=3:
            results.append(dict(scope=scope,metric=k,delta=d,priority=abs(d),message=f'Active 3-second RMS range differs by {d:+.1f} dB. Compare equivalent song sections and automation before changing compression.'))
        elif k=='vocal_space.tail_to_body_db' and abs(d)>=4:
            results.append(dict(scope=scope,metric=k,delta=d,priority=abs(d),message=f'Vocal tail/body proxy differs by {d:+.1f} dB. Audition phrase endings and reverb returns; leakage can dominate this metric.'))
    return sorted(results,key=lambda r:-r['priority'])[:8]
