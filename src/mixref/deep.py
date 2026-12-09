"""Optional sampled MoSQITo auditory models with explicit synthetic calibration."""
from __future__ import annotations
import numpy as np
from .audio import ANALYSIS_SR, EPS, summary, mid_side


def analyze(y, original_sr):
    """Run six one-second windows at normalized positions, scaled to 0.2 Pa RMS.

    Not a listening-level measurement. Window positions need not have the same
    instrumentation. Failed windows are reported individually, never zero-filled.
    """
    if original_sr<32000:
        return {"status":"unavailable","reason":"Native sample rate below 32 kHz"}
    try:
        from mosqito.sq_metrics import loudness_zwst, sharpness_din_st, roughness_dw
    except ImportError as e:
        return {"status":"unavailable","reason":f"Install the deep extra: {e}"}
    mid,_=mid_side(y); p=float(np.mean(mid**2,dtype=np.float64)); sr=ANALYSIS_SR
    if p<=EPS or len(mid)<sr: return {"status":"unavailable","reason":"Insufficient nonzero mid audio"}
    gain=.2/np.sqrt(p); rows=[]; errors=[]
    starts=sorted({max(0,min(len(mid)-sr,round(f*len(mid)-sr/2))) for f in (.12,.28,.44,.60,.76,.90)})
    for a in starts:
        segment=mid[a:a+sr].astype(float)*gain
        try:
            loud=float(loudness_zwst(segment,sr)[0]); sharp=float(sharpness_din_st(segment,sr)); rough=np.asarray(roughness_dw(segment,sr)[0],dtype=float).ravel()
            if len(rough)>3: rough=rough[1:-1]
            rows.append(dict(start_sec=a/sr,loudness_sone=loud,sharpness_acum=sharp,roughness_asper_median=float(np.median(rough)) if len(rough) else None,roughness_asper_p90=float(np.percentile(rough,90)) if len(rough) else None))
        except Exception as e:
            errors.append(dict(start_sec=a/sr,error=f'{type(e).__name__}: {e}'))
    return {"status":"ok" if rows and not errors else "partial" if rows else "unavailable","calibration":"Each analyzed file/region mid channel scaled to synthetic 80 dB SPL-equivalent RMS; not physical SPL","windows":rows,"errors":errors,"summary":{k:summary([r[k] for r in rows if r[k] is not None]) for k in ('loudness_sone','sharpness_acum','roughness_asper_median','roughness_asper_p90')}}
