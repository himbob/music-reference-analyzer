import sys,json,numpy as np,soundfile as sf
from scipy import signal as s
from review import paths,W
name=sys.argv[1]; y,sr=sf.read(paths[name],dtype='float32',always_2d=True); g=np.gcd(sr,32000); y=s.resample_poly(y,32000//g,sr//g,axis=0); sr=32000
# Exact ERB formula of original script, at sample rate sufficient for 14kHz metrics.
f=np.fft.rfftfreq(2048,1/sr); hz=lambda x:21.4*np.log10(1+.00437*x); inv=lambda x:(10**(x/21.4)-1)/.00437; edges=inv(np.linspace(hz(30),hz(15000),34)); centers=edges[1:-1]; fb=np.array([np.maximum(0,np.minimum((f-a)/(b-a),(c-f)/(c-b))) for a,b,c in zip(edges,edges[1:],edges[2:])]); fb/=fb.sum(1)[:,None]; fb=fb.astype('float32')
def power(x):
 frames=np.lib.stride_tricks.sliding_window_view(x,2048)[::1024]; return (np.abs(np.fft.rfft(frames*np.hanning(2048).astype('float32'),axis=1))**2).astype('float32').T
mid=y.mean(1); side=(y[:,0]-y[:,1])*.5; del y
p=power(mid); e=fb@p; total=e.sum(0)+1e-20; d=e/total; active=total>np.percentile(total,20); valid=active[:-1]&active[1:]; a,b=d[:,:-1][:,valid],d[:,1:][:,valid]; stab=(a*b).sum(0)/(np.sqrt((a*a).sum(0)*(b*b).sum(0))+1e-20); flux=np.sqrt(np.mean(np.maximum(np.diff(10*np.log10(e+1e-20),axis=1)[:,valid],0)**2,axis=0)); db=lambda a:10*np.log10(np.maximum(a,1e-30)); summ=lambda x:dict(zip(['p10','median','p90','p95'],map(float,np.percentile(x,[10,50,90,95])))); ratio=lambda a,b,c,d_: db((e[(centers>=a)&(centers<b)].sum(0)+1e-20)/(e[(centers>=c)&(centers<d_)].sum(0)+1e-20))[active]
res={'entropy':summ(-(d[:,active]*np.log2(d[:,active]+1e-20)).sum(0)/5),'occupancy':summ((d[:,active]>.01).mean(0)),'stability':summ(stab),'flux':summ(flux),'500_crowding':summ(ratio(400,650,180,400)),'forwardness':summ(ratio(1500,4000,200,1000)),'presence':summ(ratio(1800,3200,700,1500)),'air':summ(ratio(7000,14000,1000,4000)),'erb_centers':centers.tolist(),'erb_distribution':(e[:,active].sum(1)/total[active].sum()).tolist()}
# Power centroid as separate texture descriptor, no certified sharpness claim.
res['centroid_hz']=summ((f@p/(p.sum(0)+1e-20))[active]); ps=power(side); res['spatial']={str(lo)+'-'+str(hi):summ(db((ps[(f>=lo)&(f<hi)].sum(0)+1e-20)/(p[(f>=lo)&(f<hi)].sum(0)+1e-20))[active]) for lo,hi in [(150,1000),(1000,4000),(4000,14000)]}; del p,ps
# Envelope modulation proxy, not ISO/DIN or calibrated roughness. 500 Hz envelope sampled via block RMS.
mods=[]; weights=[]
for lo,hi in [(80,160),(160,320),(320,640),(640,1280),(1280,2560),(2560,5120),(5120,10240)]:
 b=s.sosfilt(s.butter(3,[lo,hi],fs=sr,btype='bandpass',output='sos'),mid); env=np.sqrt(np.mean(b[:len(b)//64*64].reshape(-1,64)**2,axis=1)); mf,mp=s.welch(env,fs=500,nperseg=1000,noverlap=500); mods.append(float(mp[(mf>=30)&(mf<=150)].sum()/(mp[(mf>=.5)&(mf<=150)].sum()+1e-20))); weights.append(float(np.mean(b*b)))
res['fast_modulation_proxy']=float(np.average(mods,weights=weights)); res['mod_per_band']=mods
(W/(name+'_auditory.json')).write_text(json.dumps(res,indent=2)); print(name,{k:round(v['median'],3) if isinstance(v,dict) and 'median' in v else v for k,v in res.items() if k not in ['erb_centers','erb_distribution','spatial','mod_per_band']})
