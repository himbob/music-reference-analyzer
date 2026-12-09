from review import *
import zipfile
v=loadmod('vocal','vocal_space_analyzer (1) (2).py'); v.librosa=None # use existing scipy/numpy fallback to avoid JIT latency
name=sys.argv[1]
if name=='Reference':
 with zipfile.ZipFile(P/'Blows.zip') as z:
  member=next(n for n in z.namelist() if n.endswith('_Vocals.wav')); path=z.extract(member,W)
else: path=P/'VoxStackDeathLiar2.wav'
r=v.analyze_file(str(path),name); r['basic'].pop('integrated_lufs',None); r['basic'].pop('peak_dbfs',None); r['basic'].pop('rms_dbfs',None); (W/(name+'_vocal.json')).write_text(json.dumps(r,indent=2)); print(name, r['basic'],r['tail'],r['space_tags'])
