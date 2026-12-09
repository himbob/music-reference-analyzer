import os, sys, json, warnings, importlib.util, numpy as np, soundfile as sf
from scipy import signal as sig
from pathlib import Path
import pyloudnorm as pyln
P=Path('/mnt/data'); W=P/'mix5_work'
paths={'Mix3':P/'Make Death a Liar_try_Final_Mix3.wav','Mix4':P/'Make Death a Liar_try_Final_Mix4.wav','Mix5':P/'Make Death a Liar_try_Final_Mix5.wav','Reference':P/"03 - Damien Rice - The Blower's Daughter.wav"}
def loadmod(name,file):
 s=importlib.util.spec_from_file_location(name,P/file); m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
fixed=loadmod('fixed','dirtyballs_compare_fixed (1) (2).py'); enhanced=loadmod('enhanced','dirtyballs_compare_enhanced-1 (2).py')
# Use the original independent routines but not their hard-coded KALEO CLI/cache.
# Compact new metrics supplement existing results, using Welch on stereo rather than mono.
db=lambda x: 10*np.log10(np.maximum(x,1e-30))
def summary(v): return dict(zip(['p10','median','p90','p95'],map(float,np.percentile(v,[10,50,90,95]))))
def bandspec(y,sr):
 f,p=sig.welch(y,fs=sr,nperseg=8192,noverlap=4096,axis=0,scaling='density'); m=(f>=20)&(f<16000); tot=p[m].mean(axis=1).sum(); return {k:float(db(p[(f>=a)&(f<b)].mean(axis=1).sum()/tot)) for k,a,b in enhanced.bands}
def analyze(name):
 path=paths[name]; y,sr=sf.read(path,dtype='float32',always_2d=True); n=len(y); meter=pyln.Meter(sr); loud=float(meter.integrated_loudness(y)); gain=10**((-23-loud)/20); y*=gain
 # 100ms power blocks, 0.5s local stereo statistics and rolling RMS.
 hop=sr//10; x=y[:n//hop*hop].reshape(-1,hop,2); pp=np.mean(x*x,axis=(1,2),dtype=np.float64); mid=np.mean(x,axis=2); side=(x[:,:,0]-x[:,:,1])*.5; pm=np.mean(mid*mid,axis=1,dtype=np.float64); ps=np.mean(side*side,axis=1,dtype=np.float64); pl=np.mean(x[:,:,0]**2,axis=1,dtype=np.float64); pr=np.mean(x[:,:,1]**2,axis=1,dtype=np.float64); pk=np.max(np.abs(x),axis=(1,2));
 def rolling(p,w): return np.convolve(p,np.ones(w)/w,'valid')
 dyn={};
 for w in [4,10,30,100,300]:
  l=db(rolling(pp,w)); active=l>np.percentile(l,95)-30; v=l[active]; dyn[str(w/10)]={'all':float(np.percentile(l,95)-np.percentile(l,10)),'active':float(np.percentile(v,95)-np.percentile(v,10)),'stats':summary(v),'excluded':int((~active).sum())}
 a=rolling(pp,5)[::5]; m=rolling(pm,5)[::5]; s=rolling(ps,5)[::5]; aa=db(a)>np.percentile(db(a),95)-30; widths=db(s/m); corr=(m-s)/(m+s+1e-30); loss=db(m/(m+s+1e-30)); bal=db(rolling(pr,5)[::5]/rolling(pl,5)[::5]);
 rows=[]
 for i in range(0,len(pp)-9,100):
  sl=slice(i,min(i+100,len(pp))); rows.append({'t':i/10,'rms':float(db(pp[sl].mean())),'width':float(db(ps[sl].mean()/pm[sl].mean())),'balance':float(db(pr[sl].mean()/pl[sl].mean())),'crest':float(db(pk[sl].max()**2/pp[sl].mean()))})
 res={'duration':n/sr,'sr':sr,'crest':float(db(np.max(np.abs(y))**2/np.mean(y*y,dtype=np.float64))),'width':float(db(ps.mean()/pm.mean())),'mono_loss':float(db(pm.mean()/pp.mean())),'balance':float(db(pr.mean()/pl.mean())),'corr':float(np.corrcoef(y.T)[0,1]),'bands':bandspec(y,sr),'dynamics':dyn,'local_width':summary(widths[aa]),'local_mono_loss':summary(loss[aa]),'negative_corr_windows_pct':float(np.mean(corr[aa]<0)*100),'local_balance':summary(bal[aa]),'intervals':rows,'local_crest':summary(db(np.maximum.reduceat(pk[:len(pk)//5*5],np.arange(0,len(pk)//5*5,5))**2/a)[aa])}
 # Stereo bands using common Welch method; compute full-mix mono risk per band.
 f,p=sig.welch(np.column_stack((y.mean(1),(y[:,0]-y[:,1])*.5)),fs=sr,nperseg=8192,noverlap=4096,axis=0,scaling='density'); res['bandwidth']={k:float(db(p[(f>=a)&(f<b),1].sum()/p[(f>=a)&(f<b),0].sum())) for k,a,b in enhanced.stereo_bands}
 # Retain matched half-second curves, no mastering loudness fields.
 np.savez(W/(name+'_curves.npz'),t=np.arange(len(a))*.5,rms=db(a),width=widths,loss=loss,balance=bal,active=aa)
 del y,x,mid,side
 return res
if __name__=='__main__':
 name=sys.argv[1]; res=analyze(name); (W/(name+'.json')).write_text(json.dumps(res,indent=2)); print(name,json.dumps({k:v for k,v in res.items() if k not in ['intervals','dynamics']},indent=1)); print('dynamics', {k:(v['all'],v['active']) for k,v in res['dynamics'].items()})
