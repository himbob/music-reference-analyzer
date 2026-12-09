"""Local Streamlit interface. Run using ./launch.command or the documented CLI.

Paths are read from the local filesystem; no uploads or cloud service are needed.
The shared engine owns all analysis logic, caching and report creation.
"""
from pathlib import Path
import json
import io
import numpy as np
import soundfile as sf
import streamlit as st
import streamlit.components.v1 as components
from mixref.model import Project, Settings, MODES
from mixref.project import run, DEFAULT_CACHE
from mixref.report import write

st.set_page_config(page_title='Music Reference Analyzer',layout='wide')
st.title('Music Reference Analyzer')
st.caption('Local full-mix and stem comparisons · v0.1.0 · Audio stays on your computer')


def stem_map(text):
    """Parse one role=absolute/path per line, preserving spaces in filenames."""
    out={}
    for line in text.splitlines():
        if not line.strip():continue
        role,sep,path=line.partition('=');role=role.strip().casefold();path=path.strip()
        if not sep or not role or not path:raise ValueError('Each stem line must be role=/path/to/file.wav')
        if role in out:raise ValueError(f'Duplicate role: {role}')
        out[role]=path
    return out


def lines(s):
    """Format the saved role mapping for the editable UI."""
    return '\n'.join(f'{k}={v}' for k,v in s.get('stems',{}).items())


def preview(path,gain,start,seconds):
    """Return a short excerpt at a shared, clipping-safe gain as PCM WAV."""
    with sf.SoundFile(path) as f:
        f.seek(min(int(start*f.samplerate),len(f)-1));y=f.read(int(seconds*f.samplerate),dtype='float32',always_2d=True);sr=f.samplerate
    b=io.BytesIO();sf.write(b,np.clip(y*10**(gain/20),-1,1),sr,format='WAV',subtype='PCM_16');return b.getvalue()

with st.sidebar:
    st.header('Settings')
    mode=st.selectbox('Analysis depth',MODES,index=1,help='Deep adds optional MoSQITo metrics; Complete is recommended.')
    level=st.number_input('Level-match target (LUFS)',-50.,-5.,-23.,1.)
    threads=st.slider('Numerical-library thread limit',1,8,1)
    output=st.text_input('Report directory',str(Path.home()/'Music'/'MixRef Reports'))
    cache=st.text_input('Metric cache directory',str(DEFAULT_CACHE))
    use_cache=st.checkbox('Reuse cached file metrics',True)
    previous=st.text_input('Previous report.json (optional)')
    st.caption('The thread limit is not a system-wide CPU throttle. Avoid deep mode while recording.')

manifest=st.text_input('Existing project.json (optional)',placeholder='/Volumes/T9/.../project.json')
if st.button('Load project'):
    try:
        p=Project.load(Path(manifest)).as_dict();st.session_state['loaded']=p
        for side in ('target','reference'):
            s=p[side];st.session_state[f'{side}_mix']=s['mix'];st.session_state[f'{side}_stems']=lines(s);st.session_state[f'{side}_aligned']=s['aligned'];st.session_state[f'{side}_separated']=s['separated']
        st.session_state['project_name']=p['name'];st.session_state['section_text']=json.dumps(p['sections'],indent=2)
        st.success('Loaded project')
    except Exception as e:st.error(str(e))

name=st.text_input('Project / mix version name','My mix',key='project_name')
a,b=st.columns(2); songs={}
for col,side in [(a,'target'),(b,'reference')]:
    with col:
        st.subheader('Your mix' if side=='target' else 'Reference')
        mix=st.text_input('Full mix audio path',key=f'{side}_mix',placeholder='/Volumes/T9/.../Mix.wav')
        stems=st.text_area('Stem mapping (one role=path per line)',key=f'{side}_stems',height=170,placeholder='vocals=/Volumes/T9/.../Vocals.wav\nbass=/Volumes/T9/.../Bass.wav')
        aligned=st.checkbox('Stems start and end with the full mix',key=f'{side}_aligned')
        separated=st.checkbox('AI-separated stems / source separation',key=f'{side}_separated')
        songs[side]=(mix,stems,aligned,separated)
        # A local directory listing is a convenience, never automatic role mapping.
        folder=st.text_input('Browse stem directory (optional)',key=f'{side}_folder')
        if folder:
            try:
                paths=[str(x) for x in sorted(Path(folder).expanduser().iterdir()) if x.is_file() and x.suffix.lower() in ('.wav','.aif','.aiff','.flac','.ogg','.mp3','.caf')]
                st.code('\n'.join(paths) or 'No supported files found',language=None)
            except OSError as e:st.warning(str(e))
with st.expander('Explicit section matching (optional)'):
    section_text=st.text_area('JSON list of named regions in seconds',value='[]',key='section_text',help='Example: [{"name":"Chorus", "target":[30,60], "reference":[45,75]}]')

if st.button('Run analysis',type='primary'):
    try:
        data={'name':name,'sections':json.loads(section_text)}
        for side,(mix,stems,aligned,separated) in songs.items():data[side]={'mix':mix,'stems':stem_map(stems),'aligned':aligned,'separated':separated}
        project=Project.from_dict(data); opts=Settings(mode,level,threads); old=json.loads(Path(previous).expanduser().read_text()) if previous.strip() else None
        progress=st.empty()
        with st.spinner('Analyzing audio files sequentially…'):
            result=run(project,opts,Path(cache) if use_cache else None,lambda msg:progress.info(msg),old);dest=write(result,Path(output));st.session_state['result']=result;st.session_state['dest']=str(dest)
        progress.success('Analysis complete')
    except Exception as e:st.exception(e)

if 'result' in st.session_state:
    r=st.session_state['result'];dest=Path(st.session_state['dest']);c=r['comparison'];st.divider();st.header(r['project']['name']);st.caption(str(dest))
    st.success(f"Saved reports · {r['cache']['hits']} cached files · {r['cache']['misses']} newly analyzed")
    for w in r['warnings']:st.warning(w)
    t=r['target']['mix']['metrics']['basic'];ref=r['reference']['mix']['metrics']['basic']
    columns=st.columns(3)
    for col,key,label in zip(columns,['integrated_lufs','crest_db','true_peak_est_dbtp'],['Integrated LUFS','Crest factor (dB)','True peak estimate (dBTP)']):
        v=t.get(key);rv=ref.get(key);col.metric(label,'N/A' if v is None else f'{v:.2f}',None if v is None or rv is None else f'{v-rv:+.2f} vs reference',delta_color='off')
    for row in c['observations'][:12]:st.write(f"**{row['scope']}** — {row['message']}")
    st.subheader('Full-mix and stem results')
    scope=st.selectbox('Comparison',['Full mix']+list(c['stems']))
    pair=c['mix'] if scope=='Full mix' else c['stems'][scope];st.dataframe(pair['metrics'],hide_index=True,use_container_width=True)
    for note in pair['notes']:st.info(note)
    if c['balance_delta']:st.subheader('Relative stem balance');st.dataframe([{'role':k,**v} for k,v in c['balance_delta'].items()],hide_index=True,use_container_width=True)
    st.subheader('Level-matched listening excerpts')
    st.caption('Up to 15 seconds per mix. Both use the requested LUFS match and a common additional attenuation if necessary; not synchronized by tempo.')
    ac,bc=st.columns(2);start_a=ac.number_input('Target start seconds',min_value=0.,value=0.);start_b=bc.number_input('Reference start seconds',min_value=0.,value=0.)
    if st.button('Prepare listening excerpts'):
        try:
            ga=t['level_match_gain_db'];gb=ref['level_match_gain_db']
            if ga is None or gb is None:raise ValueError('Both mixes need valid integrated loudness')
            if start_a>=t['duration_sec'] or start_b>=ref['duration_sec']:raise ValueError('Start position is outside audio')
            extra=min(0.,-1-max((t.get('true_peak_est_dbtp') or t['sample_peak_dbfs'])+ga,(ref.get('true_peak_est_dbtp') or ref['sample_peak_dbfs'])+gb))
            ac.audio(preview(r['target']['mix']['source']['path'],ga+extra,start_a,15),format='audio/wav');bc.audio(preview(r['reference']['mix']['source']['path'],gb+extra,start_b,15),format='audio/wav')
        except Exception as e:st.error(str(e))
    st.subheader('Saved reports')
    cols=st.columns(4)
    for col,file,label,mime in zip(cols,['report.html','report.json','metrics.csv','summary.md'],['HTML report','Full JSON','CSV metrics','Markdown summary'],['text/html','application/json','text/csv','text/markdown']):
        col.download_button(label,(dest/file).read_bytes(),file_name=file,mime=mime)
    st.download_button('Save reusable project manifest',(dest/'project.json').read_bytes(),file_name='project.json',mime='application/json')
    with st.expander('View complete offline HTML report',expanded=True):
        components.html((dest/'report.html').read_text(),height=1000,scrolling=True)
