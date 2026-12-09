"""Synthetic measurement and edge-case tests; no private or commercial recordings."""
import json
from pathlib import Path
import numpy as np
import pytest
import soundfile as sf
from mixref.audio import loudness, true_peak
from mixref.engine import Analyzer, analyze_file, clean
from mixref.model import Project, Settings
from mixref.project import run
from mixref.report import write

SR=48000


def tone(hz=500,amplitude=.1,seconds=4,sr=SR):
    """Deterministic sinusoid, used to verify known power/frequency relationships."""
    return amplitude*np.sin(2*np.pi*hz*np.arange(round(sr*seconds))/sr)


def wav(tmp_path,name,y,sr=SR):
    """Write a float WAV without quantization or clipping."""
    p=tmp_path/name;sf.write(p,y,sr,subtype='FLOAT');return p


def test_levels_and_gain_invariance(tmp_path):
    y=tone();p=wav(tmp_path,'a.wav',np.column_stack((y,y)));q=wav(tmp_path,'b.wav',np.column_stack((y*2,y*2)))
    a=analyze_file(p,Settings('quick'));b=analyze_file(q,Settings('quick'))
    assert a['basic']['sample_peak_dbfs']==pytest.approx(-20,abs=.01)
    assert a['basic']['crest_db']==pytest.approx(3.0103,abs=.01)
    assert b['basic']['integrated_lufs']-a['basic']['integrated_lufs']==pytest.approx(6.0206,abs=.01)
    assert b['spectral']['full']['matched_band_power_dbfs']['500-1k']==pytest.approx(a['spectral']['full']['matched_band_power_dbfs']['500-1k'],abs=.01)
    assert a['stereo']['lr_correlation']==pytest.approx(1)
    assert a['stereo']['mono_fold_loss_db']==pytest.approx(0)


def test_antiphase_keeps_channel_spectral_energy(tmp_path):
    y=tone(80);p=wav(tmp_path,'anti.wav',np.column_stack((y,-y)))
    m=analyze_file(p,Settings('quick'))
    assert m['stereo']['lr_correlation']==pytest.approx(-1)
    assert m['stereo']['mono_fold_loss_db']<=-100
    assert m['spectral']['full']['band_fraction_db']['80-120']>-6
    assert m['stereo']['side_mid_db'] is None


def test_mono_low_sr_short_silent(tmp_path):
    p=wav(tmp_path,'mono.wav',tone(440,seconds=.2,sr=22050),22050)
    r=analyze_file(p,Settings('complete'),vocal=True)
    assert r['basic']['channels']==1 and r['basic']['integrated_lufs'] is None
    assert r['spectral']['full']['band_fraction_db']['8-16k'] is None
    assert r['auditory']['status']=='unavailable'
    assert r['dynamics']['ranges']['30']['window_count']==0
    silent=wav(tmp_path,'silence.wav',np.zeros((SR,2)));s=analyze_file(silent,Settings('complete'),vocal=True)
    assert s['basic']['silent'] and s['basic']['integrated_lufs'] is None
    assert s['spectral']['full']['band_fraction_db']['20-40'] is None
    assert s['vocal_space']['rt60_proxy_sec'] is None
    json.dumps(clean(s),allow_nan=False)


def test_true_peak_estimate_not_below_sample_peak():
    y=tone(11000,seconds=.2).astype('float32')[:,None]
    assert true_peak(y,SR)>=20*np.log10(np.max(np.abs(y)))-1e-6


def test_complete_auditory_and_vocal(tmp_path):
    y=tone(900);y[SR:2*SR]*=0;y[3*SR:]*=0
    p=wav(tmp_path,'vox.wav',np.column_stack((y,y)));r=analyze_file(p,Settings('complete'),vocal=True)
    assert r['auditory']['status']=='ok'
    assert sum(r['auditory']['erb_distribution'])==pytest.approx(1,abs=1e-5)
    assert r['vocal_space']['interval_count']>=1
    assert r['basic']['true_peak_est_dbtp'] is not None
    assert r['basic']['lra_lu'] is not None


def test_cache_content_and_settings(tmp_path):
    p=wav(tmp_path,'a.wav',tone(seconds=1));a=Analyzer(Settings('quick'),tmp_path/'cache')
    assert not a.file(p)['source']['cache_hit'];assert a.file(p)['source']['cache_hit']
    wav(tmp_path,'a.wav',tone(amplitude=.2,seconds=1));assert not a.file(p)['source']['cache_hit']
    b=Analyzer(Settings('quick',-20),tmp_path/'cache');assert not b.file(p)['source']['cache_hit']


def test_project_sections_overlap_reports_and_history(tmp_path):
    y=tone(80,seconds=2);v=tone(600,seconds=2);data={'name':'<Demo>','sections':[{'name':'Verse','target':[.5,1.5],'reference':[.5,1.5]}]}
    for side,gain in [('target',1.5),('reference',1.)]:
        data[side]={'mix':str(wav(tmp_path,f'{side}mix.wav',gain*y+v)),'stems':{'bass':str(wav(tmp_path,f'{side}bass.wav',gain*y)),'vocals':str(wav(tmp_path,f'{side}vox.wav',v))},'aligned':True,'separated':side=='reference'}
    p=Project.from_dict(data);settings=Settings('complete');r=run(p,settings,tmp_path/'cache')
    assert r['target']['overlap']['pairs'][0]['overlap']['median']<.2
    assert r['comparison']['balance_delta']['bass']['rms_relative_mix_db']>0
    assert 'Verse' in r['sections'] and len(r['sections']['Verse']['comparison']['stems'])==2
    dest=write(r,tmp_path/'reports');loaded=json.loads((dest/'report.json').read_text());assert loaded['schema_version']==1
    assert '&lt;Demo&gt;' in (dest/'report.html').read_text();assert (dest/'metrics.csv').stat().st_size>100
    again=run(p,settings,tmp_path/'cache',previous=loaded);assert again['cache']['misses']==0 and again['history']['same_reference']
    assert all(x['delta']==0 for x in again['history']['comparison']['mix']['metrics'] if x['delta'] is not None)


def test_alignment_and_manifest_validation(tmp_path):
    p=wav(tmp_path,'a.wav',tone(seconds=1));q=wav(tmp_path,'b.wav',tone(seconds=1))
    project=Project.from_dict({'target':{'mix':str(p),'stems':{'bass':str(q)}},'reference':{'mix':str(p)}})
    r=run(project,Settings('complete'),None)
    assert r['target']['overlap']['status']=='unavailable' and r['comparison']['unmatched_target']==['bass']
    with pytest.raises(ValueError):Project.from_dict({'target':{'mix':str(p),'stems':{'BASS':str(q),'bass':str(q)}},'reference':{'mix':str(p)}})


def test_deep_backend_explicit_status(tmp_path):
    p=wav(tmp_path,'short.wav',tone(seconds=.5));r=analyze_file(p,Settings('deep'))
    assert r['psychoacoustic']['status']=='unavailable'
