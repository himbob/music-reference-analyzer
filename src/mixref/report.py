"""Portable offline HTML, CSV, JSON and compact Markdown diagnostic exports."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import csv
import html
import math
import re
import uuid
from .engine import atomic_json


def fmt(x):
    """Readable numbers with missing values distinguished from zero."""
    return '—' if x is None else f'{x:.2f}' if isinstance(x,(float,int)) else str(x)


def _esc(x): return html.escape(str(x),quote=True)


def table(headers,rows):
    """Render an escaped semantic table; never treat file names as markup."""
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{_esc(h)}</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{_esc(fmt(x))}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'


def chart(title,series,log_x=False,x_label='',y_label=''):
    """Small offline SVG line chart with independently timed target/reference curves."""
    series=[(name,[(float(x),float(y)) if y is not None and math.isfinite(y) and (not log_x or x>0) else (float(x),None) for x,y in vals],color) for name,vals,color in series]
    all_pts=[(math.log10(x) if log_x else x,y) for _,vals,_ in series for x,y in vals if y is not None]
    if not all_pts:return '<p>No valid curve values.</p>'
    xx,yy=zip(*all_pts); lo,hi=min(xx),max(xx); low,high=min(yy),max(yy)
    if hi==lo: hi=lo+1
    if high==low: high=low+1; low-=1
    W,H=780,260; left,right,top,bottom=72,20,18,42
    sx=lambda x:left+(x-lo)/(hi-lo)*(W-left-right)
    sy=lambda y:top+(high-y)/(high-low)*(H-top-bottom)
    pieces=[f'<figure><figcaption>{_esc(title)}</figcaption><svg viewBox="0 0 {W} {H}" role="img" aria-label="{_esc(title)}">']
    for i in range(5):
        v=low+(high-low)*i/4; y=sy(v); pieces.append(f'<path d="M{left} {y:.2f} H{W-right}" stroke="#39495b"/><text x="{left-8}" y="{y+4:.2f}" text-anchor="end">{v:.0f}</text>')
    ticks=[20,50,100,200,500,1000,2000,5000,10000,16000] if log_x else [lo+(hi-lo)*i/5 for i in range(6)]
    for tick in ticks:
        v=math.log10(tick) if log_x else tick
        if lo<=v<=hi:
            x=sx(v); pieces.append(f'<path d="M{x:.2f} {top} V{H-bottom}" stroke="#29394a"/><text x="{x:.2f}" y="{H-bottom+18}" text-anchor="middle">{tick:.0f}</text>')
    for name,vals,color in series:
        path=[]; pen=False
        for x,y in vals:
            if y is None: pen=False; continue
            path.append(f'{"L" if pen else "M"}{sx(math.log10(x) if log_x else x):.2f},{sy(y):.2f}'); pen=True
        pieces.append(f'<path d="{" ".join(path)}" fill="none" stroke="{color}" stroke-width="1.8" vector-effect="non-scaling-stroke"/>')
    pieces.append(f'<text x="{(left+W-right)/2}" y="{H-4}" text-anchor="middle">{_esc(x_label)}</text><text transform="translate(14 {H/2}) rotate(-90)" text-anchor="middle">{_esc(y_label)}</text></svg><div class="legend">')
    pieces.extend(f'<span style="color:{color}">● {_esc(name)}</span>' for name,_,color in series); pieces.append('</div></figure>'); return ''.join(pieces)


def _pair_html(a,b,comparison,title):
    """Report full-mix or stem metrics, matching plots and complete scalar table."""
    aa=a['metrics']; bb=b['metrics']; rows=comparison['metrics']; lookup={r['metric']:r for r in rows}
    keys=['basic.integrated_lufs','basic.sample_peak_dbfs','basic.true_peak_est_dbtp','basic.rms_dbfs','basic.crest_db','basic.lra_lu','stereo.lr_correlation','stereo.side_mid_db','stereo.mono_fold_loss_db','dynamics.ranges.3.active_range_db','dynamics.ranges.30.all_range_db']
    colors=['#5ac8fa','#f4b860']; out=[f'<h3>{_esc(title)}</h3>',f'<p class="muted">Target: {_esc(a["source"]["path"])}<br>Reference: {_esc(b["source"]["path"])}</p>',table(('Metric','Target','Reference','Δ target − ref'),[(k,*[lookup.get(k,{}).get(x) for x in ('target','reference','delta')]) for k in keys])]
    for note in comparison['notes']: out.append(f'<p class="warn">{_esc(note)}</p>')
    for region in ('full','max_rms_passage'):
        curves=[(n,list(zip(m['spectral'][region]['curve_hz'],m['spectral'][region]['curve_matched_dbfs_per_hz'])),c) for n,m,c in zip(('Target','Reference'),(aa,bb),colors)]
        out.append(chart(('Whole file' if region=='full' else 'Maximum RMS passage')+' · matched spectral density',curves,True,'Frequency (Hz)','dBFS/Hz'))
    out.append(chart('0.5-second RMS movement (matched gain; independent song time)',[(n,[(r['t'],r['matched_rms_dbfs']) for r in m['dynamics']['timeline']],c) for n,m,c in zip(('Target','Reference'),(aa,bb),colors)],False,'Seconds','dBFS'))
    out.append(chart('0.5-second stereo width (target vs reference)',[(n,[(r['t'],r['side_mid_db'] if r['active'] else None) for r in m['dynamics']['timeline']],c) for n,m,c in zip(('Target','Reference'),(aa,bb),colors)],False,'Seconds','Side / mid (dB)'))
    out.append('<p class="muted">Higher side-to-mid values indicate more side energy relative to the center. This ratio is independent of overall gain, so loudness normalization does not change it. Inactive intervals, mono inputs and undefined ratios are omitted. Each track uses its own elapsed time; musical sections are not automatically aligned.</p>')
    out.append(chart('0.5-second mono fold-down loss',[(n,[(r['t'],r['mono_fold_loss_db'] if r['active'] else None) for r in m['dynamics']['timeline']],c) for n,m,c in zip(('Target','Reference'),(aa,bb),colors)],False,'Seconds','dB'))
    if aa.get('auditory',{}).get('status')==bb.get('auditory',{}).get('status')=='ok':
        out.append(chart('ERB auditory distribution (mid channel)',[(n,list(zip(m['auditory']['erb_centers_hz'],m['auditory']['erb_distribution'])),c) for n,m,c in zip(('Target','Reference'),(aa,bb),colors)],True,'Frequency (Hz)','Relative share'))
    for name,m in [('Target',aa),('Reference',bb)]:
        if m.get('delay_candidates'):
            out.append(f'<details><summary>{name} delay/rhythm candidates (low confidence)</summary>'+table(('Delay ms','Strength','Prominence'),[(v['delay_ms'],v['strength'],v['prominence']) for v in m['delay_candidates']])+'</details>')
    out.append('<details><summary>All comparable scalar metrics</summary>'+table(('Metric','Target','Reference','Delta'),[(r['metric'],r['target'],r['reference'],r['delta']) for r in rows])+'</details>');return ''.join(out)


def _group_html(group,title):
    """Report all pair comparisons, level offsets, unmatched stems and overlap."""
    a,b,c=group['target'],group['reference'],group['comparison']; out=[f'<h2>{_esc(title)}</h2>']
    if c['observations']:
        out.append('<h3>Listening priorities</h3><ol>'+''.join(f'<li><strong>{_esc(r["scope"])}</strong>: {_esc(r["message"])}</li>' for r in c['observations'][:15])+'</ol>')
    out.append(_pair_html(a['mix'],b['mix'],c['mix'],'Full mix'))
    if a['stems'] or b['stems']:
        out.append('<h3>Stem level offsets relative to each full mix (dB RMS)</h3>')
        out.append(table(('Role','Target','Reference','Δ'),[(k,a['balance'].get(k,{}).get('rms_relative_mix_db'),b['balance'].get(k,{}).get('rms_relative_mix_db'),c['balance_delta'].get(k,{}).get('rms_relative_mix_db')) for k in sorted(a['stems'].keys()|b['stems'].keys())]))
        out.append(f'<p>Unmatched target: {_esc(", ".join(c["unmatched_target"]) or "None")} · reference: {_esc(", ".join(c["unmatched_reference"]) or "None")}</p>')
    for side,s in (('Target',a),('Reference',b)):
        ov=s['overlap']; out.append(f'<h3>{side}: inter-stem spectral overlap proxy</h3>')
        if ov['pairs']:
            out.append(table(('Stem A','Stem B','Coactive %','Median overlap (0–1)','Largest overlapping bands'),[(p['roles'][0],p['roles'][1],100*p['coactive_fraction'],p['overlap']['median'],', '.join(k for k,v in sorted(p['overlap_by_band'].items(),key=lambda x:-x[1])[:3])) for p in ov['pairs']]))
        else: out.append(f'<p>{_esc(ov.get("reason") or ov["status"])}</p>')
        if ov.get('skipped'): out.append('<p class="warn">'+_esc('; '.join(ov['skipped']))+'</p>')
    if c.get('overlap_delta'):
        out.append('<h3>Inter-stem relationship comparison</h3>'+table(('Stem pair','Target overlap','Reference overlap','Delta','Coactive fraction delta'),[(' / '.join(p['roles']),p['target_overlap'],p['reference_overlap'],p['overlap_delta'],p['coactive_fraction_delta']) for p in c['overlap_delta']]))
    for role,comp in c['stems'].items():
        out.append('<details><summary>Stem comparison: '+_esc(role)+'</summary>'+_pair_html(a['stems'][role],b['stems'][role],comp,role)+'</details>')
    return ''.join(out)


def html_report(report):
    """Self-contained HTML, no CDN, tracking, external scripts or audio payload."""
    title=report['project']['name']; css='''*{box-sizing:border-box}body{margin:0;background:#101923;color:#e6edf5;font:15px/1.55 system-ui,sans-serif}main{max-width:1100px;margin:auto;padding:32px}h1,h2,h3{line-height:1.2}h2{border-top:1px solid #39495b;padding-top:24px;margin-top:36px}h3{margin-top:24px}.muted{color:#a8bacd;overflow-wrap:anywhere}.warn{color:#f4b860}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{padding:8px 12px;border-bottom:1px solid #2b3a4a;text-align:left}th{background:#243345}td:not(:first-child){text-align:right}figure{margin:24px 0;padding:14px;background:#192635;border-radius:8px}figcaption,summary{font-weight:650}svg{display:block;width:100%;height:auto}svg text{font-size:11px;fill:#b7c8d8}.legend{display:flex;gap:22px;font-size:13px}details{margin:14px 0;padding:12px;border:1px solid #39495b;border-radius:6px}summary{cursor:pointer}li{margin:6px 0}code{overflow-wrap:anywhere}@media(max-width:600px){main{padding:16px}td,th{padding:5px}}'''
    out=['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+_esc(title)+'</title><style>'+css+'</style></head><body><main>',f'<p class="muted">Music Reference Analyzer · v{_esc(report["app_version"])}</p><h1>{_esc(title)}</h1><p>{_esc(report["created_utc"])} · {_esc(report["settings"]["mode"])} mode · match target {report["settings"]["match_lufs"]} LUFS · cache hits {report["cache"]["hits"]}</p><p>All deltas are target minus reference. Differences are evidence for listening, not instructions to copy the reference. The reference and target timelines are not beat-aligned.</p>']
    out.extend(f'<p class="warn">{_esc(w)}</p>' for w in report['warnings']);out.append(_group_html(report,'Whole-song analysis'))
    for k,g in report['sections'].items():out.append(_group_html(g,'Section: '+k))
    if report['history']:
        h=report['history'];out.append(f'<h2>Prior target version</h2><p>{_esc(h["previous_project"])} · {_esc(h["previous_created"])} · Same reference mix: {h["same_reference"]}</p>');out.append(table(('Metric','Current','Previous','Δ'),[(r['metric'],r['target'],r['reference'],r['delta']) for r in h['comparison']['mix']['metrics']]))
    out.append('<p class="muted">Complete per-file data, timeline frames, unmatched stems and optional model windows are in report.json. See docs/METRICS.md for exact definitions.</p></main></body></html>');return ''.join(out)


def markdown(report):
    """Compact, copyable diagnostic summary for independent interpretation."""
    c=report['comparison']; out=[f'# {report["project"]["name"]} — mix analysis','',f'Mode: {report["settings"]["mode"]}; matched to {report["settings"]["match_lufs"]} LUFS. All deltas target minus reference.','', '## Key full-mix measurements','','| Metric | Target | Reference | Delta |','|---|---:|---:|---:|']
    for r in c['mix']['metrics']:
        k=r['metric']
        if k.startswith(('basic.','stereo.','spectral.full.matched_band_power_dbfs.')) or k in ('dynamics.ranges.3.active_range_db','dynamics.ranges.30.all_range_db'):
            out.append(f'| {k} | {fmt(r["target"])} | {fmt(r["reference"])} | {fmt(r["delta"])} |')
    out+=['','## Stem balance deltas','']+[f'- {k}: RMS {fmt(v["rms_relative_mix_db"])} dB; LUFS {fmt(v["lufs_relative_mix_lu"])} LU' for k,v in c['balance_delta'].items()]
    out+=['','## Listening priorities','']+[f'- **{r["scope"]}**: {r["message"]}' for r in c['observations']]
    out+=['','## Limitations and warnings','']+[f'- {w}' for w in report['warnings']+c['mix']['notes']]
    out+=['','See report.json and metrics.csv for complete measurements, including per-stem and section comparisons.',''];return '\n'.join(out)


def write(report,root):
    """Write a unique run directory; no prior report or source audio is overwritten."""
    slug=re.sub(r'[^A-Za-z0-9_-]+','-',report['project']['name']).strip('-')[:70] or 'comparison'; stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'); dest=Path(root).expanduser()/f'{slug}-{stamp}-{uuid.uuid4().hex[:6]}'; dest.mkdir(parents=True,exist_ok=False)
    atomic_json(dest/'report.json',report); atomic_json(dest/'project.json',report['project']); (dest/'report.html').write_text(html_report(report),encoding='utf-8'); (dest/'summary.md').write_text(markdown(report),encoding='utf-8')
    with (dest/'metrics.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=['section','scope','metric','target','reference','delta']);w.writeheader()
        groups={'whole_song':report['comparison'],**{f'section:{k}':g['comparison'] for k,g in report['sections'].items()}}
        if report['history']:groups['prior_target']=report['history']['comparison']
        for section,c in groups.items():
            for scope,pair in [('mix',c['mix']),*[(f'stem:{k}',v) for k,v in c['stems'].items()]]:
                for r in pair['metrics']:w.writerow({'section':section,'scope':scope,**r})
    return dest.resolve()
