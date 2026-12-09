from review import *
name=sys.argv[1]; y,sr=sf.read(paths[name],dtype='float32',always_2d=True); loud=float(pyln.Meter(sr).integrated_loudness(y)); y*=10**((-23-loud)/20); g=np.gcd(sr,32000); y=sig.resample_poly(y,32000//g,sr//g,axis=0); sr=32000
# Absolute band power at common playback gain, plus relative band shares.
f,p=sig.welch(y,fs=sr,nperseg=8192,noverlap=4096,axis=0,scaling='density'); df=f[1]-f[0]; bands={k:float(db(p[(f>=a)&(f<b)].mean(1).sum()*df)) for k,a,b in enhanced.bands};
# Common 64 ms frames, contiguous spectral shape and transient descriptors.
m=y.mean(1); frames=np.lib.stride_tricks.sliding_window_view(m,2048)[::1024]; mag=np.abs(np.fft.rfft(frames*np.hanning(2048).astype('float32'),axis=1)).astype('float32'); power=mag**2; f=np.fft.rfftfreq(2048,1/sr); e=power.sum(1); active=e>np.percentile(e,20); sel=power[:,(f>=80)&(f<=14000)]; flat=np.exp(np.log(sel+1e-20).mean(1))/(sel.mean(1)+1e-20); centroid=(mag@f)/(mag.sum(1)+1e-20); # amplitude-weighted centroid proxy
log=20*np.log10(mag+1e-10); valid=active[1:]&active[:-1]; onset=np.maximum(np.diff(log,axis=0),0).mean(1)[valid];
contrast=[]
for a,b in [(80,160),(160,320),(320,640),(640,1280),(1280,2560),(2560,5120),(5120,10240)]:
 z=log[:,(f>=a)&(f<b)][active]; contrast.append(float(np.median(np.percentile(z,90,axis=1)-np.percentile(z,10,axis=1))))
res={'matched_band_power':bands,'flatness_median':float(np.median(flat[active])),'amplitude_centroid_median':float(np.median(centroid[active])),'onset_positive_flux_p95':float(np.percentile(onset,95)),'spectral_contrast_median':float(np.median(contrast))}; (W/(name+'_extra.json')).write_text(json.dumps(res,indent=2)); print(name,res)
