"""Generate a small deterministic synthetic project; no copyrighted audio included."""
import json
from pathlib import Path
import numpy as np
import soundfile as sf


def main():
    """Make aligned stereo target/reference mixes and stems for an install smoke test."""
    root=Path(__file__).resolve().parent/'demo_audio';root.mkdir(exist_ok=True);sr=48000;t=np.arange(sr*8)/sr
    data={'name':'Synthetic demo','sections':[{'name':'Middle','target':[2,6],'reference':[2,6]}]}
    for side,gain in [('target',1.4),('reference',1.0)]:
        bass=.09*gain*np.sin(2*np.pi*80*t);vocal=.07*np.sin(2*np.pi*650*t)*(.5+.5*np.sin(2*np.pi*.6*t));drums=.15*np.sin(2*np.pi*100*t)*np.exp(-18*np.mod(t,.5));stems={}
        mix=np.zeros((len(t),2))
        for k,z in [('bass',bass),('vocals',vocal),('drums',drums)]:
            y=np.column_stack((z,z));path=root/f'{side}_{k}.wav';sf.write(path,y,sr,subtype='FLOAT');stems[k]=str(path);mix+=y
        path=root/f'{side}_mix.wav';sf.write(path,mix,sr,subtype='FLOAT');data[side]={'mix':str(path),'stems':stems,'aligned':True,'separated':False}
    out=root/'project.json';out.write_text(json.dumps(data,indent=2));print(out)


if __name__=='__main__':main()
