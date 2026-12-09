from review import *
name=sys.argv[1]; y,sr=sf.read(paths[name],dtype='float32',always_2d=True)
# Original fixed and enhanced functions on a common 30-second max-RMS passage, selected without costly repeated LUFS windows.
h=sr; p=np.mean(y[:len(y)//h*h].reshape(-1,h,2)**2,axis=(1,2),dtype=np.float64); start=int(np.argmax(np.convolve(p,np.ones(30),'valid'))); clip=y[start*sr:(start+30)*sr].astype('float64'); del y
f=fixed.band_fractions(clip,sr); e=enhanced.band_fractions(clip,sr); out={'passage_start':start,'fixed_band_fractions':f,'enhanced_band_fractions':e,'max_fixed_enhanced_band_delta':max(abs(f[k]-e[k]) for k in f),'fixed_spectral_summary':fixed.spectral_summary(clip,sr),'enhanced_spectral_summary':enhanced.spectral_summary(clip,sr),'fixed_stereo':fixed.stereo_stats(clip),'enhanced_stereo':enhanced.stereo_stats(clip,sr),'enhanced_band_stereo':enhanced.band_stereo_stats(clip,sr),'fixed_rms30_range':fixed.rms30_stats(clip,sr)[0],'enhanced_delay_candidates':enhanced.envelope_autocorr_delay(clip,sr)}
(W/(name+'_legacy.json')).write_text(json.dumps(out,indent=2)); print(name,start,out['max_fixed_enhanced_band_delta'],out['enhanced_stereo'],out['enhanced_delay_candidates'])
