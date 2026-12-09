"""Sequential project orchestration and explicitly aligned stem comparisons."""
from __future__ import annotations
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from .model import Project, Settings
from .engine import Analyzer
from .compare import balance, overlap, compare_files, observations, delta
from . import __version__, SCHEMA_VERSION

DEFAULT_CACHE=Path.home()/'.cache'/'music-reference-analyzer'


def _vocal(role):
    """Recognize explicit vocal/vox roles for specialized analysis."""
    return any(token in role.casefold() for token in ('vocal','vox','voice','singer','lead vox'))


def run(project:Project,settings:Settings,cache=DEFAULT_CACHE,progress=None,previous=None):
    """Process files sequentially and build a self-contained, versioned report."""
    analyzer=Analyzer(settings,cache); progress=progress or (lambda msg:None)
    warnings=[]
    def song(s,side,region=None):
        progress(f'{side}: full mix'+(f' {region}' if region else ''))
        result={'mix':analyzer.file(s.mix,region=region),'stems':{}}
        if region and not s.aligned:
            if s.stems: warnings.append(f'{side}: section stem analysis skipped; alignment not confirmed.')
        else:
            for role,path in sorted(s.stems.items()):
                progress(f'{side}: {role}'+(f' {region}' if region else ''))
                if region:
                    import soundfile as sf
                    info=sf.info(str(path))
                    if region[1]>info.duration+.000001:
                        warnings.append(f'{side}: section {region} exceeds {role} duration; skipped.'); continue
                result['stems'][role]=analyzer.file(path,vocal=_vocal(role),region=region)
        result['balance']=balance(result)
        result['overlap']=overlap(result,s.aligned) if settings.mode!='quick' else {'status':'not_requested','pairs':[]}
        return result

    def pair(a,b):
        mix=compare_files(a['mix'],b['mix']); stems={}; suggestions=observations(mix); diffs={}
        for role in sorted(a['stems'].keys() & b['stems'].keys()):
            stems[role]=compare_files(a['stems'][role],b['stems'][role]); suggestions+=observations(stems[role],role)
            x,y=a['balance'][role],b['balance'][role]; diffs[role]={k:delta(x[k],y[k]) for k in ('rms_relative_mix_db','lufs_relative_mix_lu')}
        # Compare same-role inter-stem relationships without aligning different songs.
        oa={tuple(p['roles']):p for p in a['overlap']['pairs']}; ob={tuple(p['roles']):p for p in b['overlap']['pairs']}
        overlap_delta=[{'roles':list(k),'target_overlap':oa[k]['overlap']['median'],'reference_overlap':ob[k]['overlap']['median'],'overlap_delta':delta(oa[k]['overlap']['median'],ob[k]['overlap']['median']),'coactive_fraction_delta':delta(oa[k]['coactive_fraction'],ob[k]['coactive_fraction'])} for k in sorted(oa.keys() & ob.keys())]
        for role,values in diffs.items():
            d=values['rms_relative_mix_db']
            if d is not None and abs(d)>=3:
                suggestions.append({'scope':role,'metric':'balance.rms_relative_mix_db','delta':d,'priority':abs(d),'message':f'Relative RMS level differs by {d:+.1f} dB from the corresponding reference stem. Check export gain, section activity, and mix balance before moving the fader.'})
        return {'mix':mix,'stems':stems,'balance_delta':diffs,'overlap_delta':overlap_delta,'unmatched_target':sorted(a['stems'].keys()-b['stems'].keys()),'unmatched_reference':sorted(b['stems'].keys()-a['stems'].keys()),'observations':sorted(suggestions,key=lambda s:-s['priority'])}

    a=song(project.target,'Target'); b=song(project.reference,'Reference'); comparison=pair(a,b)
    if project.target.separated or project.reference.separated: warnings.append('At least one song uses source-separated stems: leakage and artifacts can affect all stem comparisons, levels, overlap and vocal tails.')
    if (project.target.stems and not project.target.aligned) or (project.reference.stems and not project.reference.aligned): warnings.append('Unconfirmed stem alignment: full-file stem/mix level offsets may reflect differing silence or clip duration. Time-dependent overlap is withheld.')
    if project.target.stems or project.reference.stems: warnings.append('Stem offsets are non-additive. Meaningful only with original exported levels and comparable routing/master-bus processing; never normalize each stem before export.')
    for name,s in (('Target',a),('Reference',b)):
        for role,entry in [('mix',s['mix']),*s['stems'].items()]:
            m=entry['metrics']; deep=m.get('psychoacoustic',{})
            if deep.get('status') in ('partial','unavailable'): warnings.append(f'{name} {role}: deep analysis {deep["status"]}: {deep.get("reason",str(deep.get("errors",[])))}')
    sections={}
    for section in project.sections:
        progress(f'Section: {section.name}'); x=song(project.target,'Target',section.target); y=song(project.reference,'Reference',section.reference)
        sections[section.name]={'target':x,'reference':y,'comparison':pair(x,y)}
    history=None
    if previous is not None:
        if previous.get('schema_version')!=SCHEMA_VERSION or previous.get('engine')!=analyzer.fingerprint or previous.get('settings',{}).get('match_lufs')!=settings.match_lufs:
            raise ValueError('Previous report has incompatible analysis schema/engine/match level. Reanalyze the old bounce with this version.')
        old=previous['target']; history={'previous_project':previous['project']['name'],'previous_created':previous['created_utc'],'same_reference':b['mix']['source']['sha256']==previous['reference']['mix']['source']['sha256'],'comparison':pair(a,old)}
    return {'schema_version':SCHEMA_VERSION,'app_version':__version__,'engine':analyzer.fingerprint,'created_utc':datetime.now(timezone.utc).isoformat(),'project':project.as_dict(),'settings':asdict(settings),'target':a,'reference':b,'comparison':comparison,'sections':sections,'history':history,'warnings':warnings,'cache':{'hits':analyzer.hits,'misses':analyzer.misses}}
