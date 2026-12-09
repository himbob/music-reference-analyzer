"""One-file analysis pipeline: raw digital level, shared spectra and optional modules."""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import importlib.metadata as metadata
import hashlib
import json
import os
import tempfile
import numpy as np
from threadpoolctl import threadpool_limits
from . import __version__, SCHEMA_VERSION
from . import audio, dynamics, spectral, auditory, spatial, deep
from .model import Settings


def clean(value):
    """Recursively convert NumPy values and non-finite numbers to strict JSON."""
    if isinstance(value, dict): return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value,(list,tuple,np.ndarray)): return [clean(v) for v in value]
    if isinstance(value,(bool,np.bool_)): return bool(value)
    if isinstance(value,(int,np.integer)): return int(value)
    if isinstance(value,(float,np.floating)): return audio.finite(value)
    return value


def sha256(path):
    """Hash file bytes without holding audio in memory; catches same-size edits."""
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def signature():
    """Version fingerprint for persistent metric caches."""
    deps={}
    for name in ('numpy','scipy','soundfile','pyloudnorm','mosqito'):
        try: deps[name]=metadata.version(name)
        except metadata.PackageNotFoundError: deps[name]=None
    # Invalidate if an editable local engine changes without a version bump.
    code=hashlib.sha256()
    for p in sorted(Path(__file__).parent.glob('*.py')): code.update(p.read_bytes())
    return {'version':__version__,'schema':SCHEMA_VERSION,'dependencies':deps,'source_hash':code.hexdigest()}


def atomic_json(path,data):
    """Write strict JSON atomically, avoiding half-written cache/report entries."""
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf-8',delete=False) as f:
        tmp=Path(f.name)
        try: json.dump(clean(data),f,indent=2,allow_nan=False)
        except BaseException: tmp.unlink(missing_ok=True); raise
    try: os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)


def analyze_file(path: Path, settings: Settings, vocal=False, region=None):
    """Analyze one file or region, preserving its gain and native channel layout."""
    with threadpool_limits(limits=settings.threads):
        y,sr=audio.load(path,region); rms=audio.power_mean(y); peak=float(np.max(np.abs(y)))
        lufs,lra=audio.loudness(y,sr,lra=settings.mode!='quick'); gain=settings.match_lufs-lufs if lufs is not None else None
        basic={'duration_sec':len(y)/sr,'sample_rate':sr,'channels':y.shape[1],'integrated_lufs':lufs,'lra_lu':lra,'sample_peak_dbfs':float(audio.db(peak**2)),'true_peak_est_dbtp':audio.true_peak(y,sr) if settings.mode!='quick' and peak>0 else None,'rms_dbfs':float(audio.db(rms)),'crest_db':audio.ratio_db(peak**2,rms),'samples_at_or_above_full_scale':int(np.count_nonzero(np.abs(y)>=1)),'level_match_gain_db':gain,'silent':not bool(peak)}
        dyn=dynamics.analyze(y,sr,gain); stereo=dynamics.stereo(y,sr)
        a=round(dyn['max_rms_passage_start']*sr); b=min(len(y),a+round(dyn['max_rms_passage_duration']*sr)); passage_lufs,_=audio.loudness(y[a:b],sr)
        basic['max_rms_passage_lufs']=passage_lufs
        z=audio.resample(y,sr); del y
        result={'basic':basic,'stereo':stereo,'dynamics':dyn,'spectral':spectral.analyze(z,sr,gain,dyn['max_rms_passage_start'],dyn['max_rms_passage_duration'])}
        if settings.mode!='quick':
            result['auditory']=auditory.analyze(z,sr)
            result['delay_candidates']=spatial.delay_candidates(z)
            if vocal: result['vocal_space']=spatial.vocal_tails(z,sr)
        if settings.mode=='deep': result['psychoacoustic']=deep.analyze(z,sr)
        return clean(result)


class Analyzer:
    """Content-addressed per-file metric cache shared by the CLI and local UI."""
    def __init__(self,settings:Settings,cache:Path|None=None):
        self.settings=settings; self.cache=Path(cache).expanduser() if cache is not None else None; self.fingerprint=signature(); self.hits=0; self.misses=0

    def file(self,path,vocal=False,region=None):
        """Return source metadata and metrics; cached values contain no audio."""
        path=Path(path).resolve(); before=path.stat(); digest=sha256(path)
        identity=clean({'sha256':digest,'settings':asdict(self.settings),'engine':self.fingerprint,'vocal':vocal,'region':region})
        key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest(); cached=self.cache/f'{key}.json' if self.cache is not None else None
        result=None
        if cached is not None and cached.exists():
            try:
                doc=json.loads(cached.read_text()); result=doc['metrics'] if doc['identity']==identity and 'basic' in doc['metrics'] else None
            except (ValueError,OSError,KeyError,TypeError): pass
        hit=result is not None
        if not hit: result=analyze_file(path,self.settings,vocal,region)
        after=path.stat()
        if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
            raise RuntimeError(f'Audio changed during analysis: {path}. Finish the bounce first.')
        if hit: self.hits+=1
        else:
            self.misses+=1
            # Retry optional backend failures on subsequent runs rather than cache them.
            if cached is not None and result.get('psychoacoustic',{}).get('status') not in ('unavailable','partial'):
                atomic_json(cached,{'identity':identity,'metrics':result})
        return {'source':{'path':str(path),'sha256':digest,'region':region,'cache_hit':hit},'metrics':result}
