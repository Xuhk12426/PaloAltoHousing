"""Reconcile targeted SUMO reruns against the published peak measurements.

This report intentionally keeps localized crop runs and full-network-context
edge diagnostics separate from production playback data.
"""
from __future__ import annotations
import base64, gzip, hashlib, json, struct, xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/processed'
DIAG=ROOT/'simulation/work/local-diagnostics'
AUDIT=json.loads((ROOT/'research/diagnostics/reported-road-change-audit.json').read_text())
EDGE_IDS=json.loads(gzip.decompress((DATA/'diagnostics/expanded-edge-ids.json.gz').read_bytes()))
NETWORK=json.loads((DATA/'expanded-network.json').read_text())

def published(name):
    obj=json.loads((DATA/'expanded-playback'/f'{name}.json').read_text())
    raw=gzip.decompress(base64.b64decode(obj['edgeData'])); pos=0; rows={}
    for _ in obj['times']:
        n=struct.unpack_from('<I',raw,pos)[0]; pos+=4
        for edge,exp,speed,entered,starts in struct.iter_unpack('<IIHII',memoryview(raw)[pos:pos+n*18]):
            r=rows.setdefault(EDGE_IDS[edge],[0,0,0,0])
            r[0]+=exp; r[1]+=exp*speed; r[2]+=entered; r[3]+=starts
        pos+=n*18
    return obj,rows

def xml_edge_data(path):
    data={}
    with gzip.open(path,'rb') as f:
        for _,e in ET.iterparse(f,events=('end',)):
            if e.tag=='interval':
                try: begin=float(e.get('begin','0'))
                except ValueError: begin=0
                if 1800<=begin<9000:
                    for x in e.findall('edge'):
                        r=data.setdefault(x.get('id'),[0.,0.,0,0,0.])
                        exp=float(x.get('sampledSeconds','0')); speed=float(x.get('speed','0'))
                        r[0]+=exp; r[1]+=exp*speed; r[2]+=int(x.get('entered','0'))
                        r[3]+=int(x.get('departed','0')); r[4]+=float(x.get('waitingTime','0'))
                e.clear()
    return data

def val(row, scale):
    if not row or row[0]<=0:return None
    return {'mph':round(row[1]/row[0]*scale,2),'exposureVehicleSeconds':round(row[0]),
            'entered':int(row[2]),'starts':int(row[3]) if len(row)>3 else 0}

def source_val(row): return val(row,0.1*0.621371)
def candidate_val(row): return val(row,2.2369362921)

def summary(path,scheduled):
    root=ET.parse(path).getroot(); s=root.findall('step')[-1]
    n=lambda k:int(float(s.get(k,'0')))
    return {'timeSeconds':float(s.get('time','0')),'scheduled':scheduled,'loaded':n('loaded'),
      'inserted':n('inserted'),'neverInserted':scheduled-n('inserted'),
      'neverInsertedPct':round(100*(scheduled-n('inserted'))/scheduled,2),
      'arrived':n('arrived'),'unfinishedOfScheduled':scheduled-n('arrived'),
      'unfinishedOfInserted':n('inserted')-n('arrived'),'running':n('running'),'waiting':n('waiting'),
      'teleports':n('teleports'),'meanTripTimeSeconds':round(float(s.get('meanTravelTime','0')),1),
      'meanSpeedMps':round(float(s.get('meanSpeed','0')),2)}

def normalized(element):
    return (element.tag,tuple(sorted(element.attrib.items())),(element.text or '').strip(),
            tuple(normalized(child) for child in element))

def network_diff(original,candidate):
    """Compare top-level SUMO network objects semantically, streaming XML."""
    def hashes(path):
      result={}; ordinal={}
      with gzip.open(path,'rb') as f:
       depth=0
       for event,e in ET.iterparse(f,events=('start','end')):
        if event=='start': depth+=1; continue
        if depth==2:
          key=e.get('id')
          if key is None:
            ordinal[e.tag]=ordinal.get(e.tag,0)+1; key=f'#{ordinal[e.tag]}'
          result[(e.tag,key)]=hashlib.blake2b(repr(normalized(e)).encode(),digest_size=16).hexdigest()
          e.clear()
        depth-=1
      return result
    a=hashes(original); b=hashes(candidate)
    keys=set(a)|set(b); changed=sorted(k for k in keys if a.get(k)!=b.get(k))
    return {'originalObjects':len(a),'candidateObjects':len(b),
      'changedTopLevelObjects':[{'tag':tag,'id':ident} for tag,ident in changed],
      'onlyExpectedEdgeChanged':changed==[('edge','1424937048')]}

def main():
    _,base=published('am-0'); _,future=published('am-reconciled-100')
    candidate={}
    run_index=json.loads((DIAG/'full-context-run-index.json').read_text())
    for r in run_index['results']:
        variant=r.get('networkVariant','corrected-lane')
        candidate[(r['scenario'],r['seed'],variant)]=xml_edge_data(ROOT/r['edgeData'])
    cases=[]
    for label,c in AUDIT['cases'].items():
        edge=c['sumoEdgeId']; b=source_val(base.get(edge)); f=source_val(future.get(edge))
        candidates={}
        for seed in (367,368):
            cb=candidate_val(candidate[('baseline',seed,'corrected-lane')].get(edge)); cf=candidate_val(candidate[('future-3725',seed,'corrected-lane')].get(edge))
            candidates[str(seed)]={'baseline':cb,'future3725':cf,
              'futureMinusBaselineMph':round(cf['mph']-cb['mph'],2) if cb and cf else None}
        control=candidate_val(candidate[('future-3725',367,'original-lane')].get(edge))
        cases.append({'label':label,'edgeId':edge,'lengthM':c['lengthM'],'published':{
          'baseline':b,'future3725':f,'futureMinusBaselineMph':round(f['mph']-b['mph'],2) if b and f else None},
          'fullContextCorrectedLane':candidates,'fullContextOriginalLaneFutureSeed367':control,
          'laneCorrectionEffectMph':round(candidates['367']['future3725']['mph']-control['mph'],2) if candidates['367']['future3725'] and control else None})
    totals={}
    for scenario in ('baseline','future-3725'):
      for seed in (367,368):
        r=next(x for x in json.loads((DIAG/'full-context-run-index.json').read_text())['results'] if x['scenario']==scenario and x['seed']==seed)
        totals[f'{scenario}-seed{seed}']=summary(ROOT/r['summary'],177811)
    # Assert that the one candidate network edit is limited to the documented lane permission.
    original=ROOT/'simulation/work/expanded.net.xml.gz'; patched=Path('/dev/shm/paloalto-expanded-east-trimble-lane-corrected.net.xml.gz')
    lanecheck=network_diff(original,patched)
    lanecheck['soleIntendedChange']='edge 1424937048 lane index 5 allow=bicycle'; lanecheck['originalPath']=str(original.relative_to(ROOT))
    if not lanecheck['onlyExpectedEdgeChanged']:
      raise RuntimeError(f'Candidate network has unexpected object changes: {lanecheck}')
    control_result=next(x for x in run_index['results'] if x.get('networkVariant')=='original-lane')
    totals['future-3725-original-lane-seed367']=summary(ROOT/control_result['summary'],177811)
    out={'title':'Targeted traffic diagnostic reconciliation','status':'diagnostic only; not production results',
      'runs':totals,'publishedSourceMetrics':{
       'am-0':json.loads((DATA/'expanded-playback/am-0.json').read_text())['metrics'],
       'am-reconciled-100':json.loads((DATA/'expanded-playback/am-reconciled-100.json').read_text())['metrics']},
      'edgeComparisons':cases,'networkCorrection':lanecheck,
      'interpretation':[
       'All full-context runs used the complete 167,669-edge regional network, all 177,811 scheduled trips, SUMO mesoscopic mode, seed 367 or 368, traffic-light penalty 0, and edgeData for only 67 audited links. They are targeted diagnostics, not replacement scenario files.',
       'Localized boundary-replay crops did not reproduce important full-network speeds or queues at East Trimble and several future cases. Crop results are therefore not used to infer housing effects.',
       'The East Trimble 6 m link still shows about a 56–58 mph baseline/future difference in both rerun seeds after correction. Baseline exposure is only 392–394 vehicle-seconds over two hours versus 4,663–6,412 seconds in the future. This is low-exposure on a very short link, so it is not a reliable estimate of a traveler’s speed change. The adjacent 188 m link remains slow in both future runs, indicating that a queue persists on the approach.',
       'Several large changes are seed-sensitive: Donohoe Street changes by −46.22 mph in seed 367 but +0.05 mph in seed 368; Lean Avenue changes by −37.87 mph versus +42.47 mph. These edge impacts are not robust to the two tested seeds.',
       'The East Trimble permission correction is verified as the sole top-level change in the candidate SUMO network. The original-lane control reuses the same future routes, seed and SUMO settings to isolate the lane edit; results do not establish a broadly improved regional model. The candidate was not promoted into public production outputs.',
       'Un-tagged urban-road posted speed limits and actual signal/ramp-meter schedules were not available in the retained source data. No speculative speeds or signal timings were substituted.',
       'No matched independent detector observations were available for these exact links. Results are simulated, not observed, calibrated, or statistically significant.' ]}
    target=ROOT/'research/diagnostics/local-traffic-reruns.json'; target.write_text(json.dumps(out,indent=2)+'\n')
    md=['# Targeted regional traffic reruns','', '**Classification:** diagnostic only; the published production scenarios remain unchanged.','',
      '## Matched full-network runs','', 'All four runs used the full retained regional network, the full 177,811-trip schedule, SUMO 1.29 mesoscopic mode, seed 367/368, the production traffic-light penalty of 0, and a targeted 67-edge measurement list. No vehicle trajectories were recorded. The only candidate network edit marked the fifth converted passenger lane on East Trimble edge `1424937048` as bicycle-only, consistent with the OSM `cycleway:right=lane` tag.','',
      '| Run | Inserted | Never inserted | Arrived | Unfinished of scheduled | Teleports | Mean trip time (s) |', '|---|---:|---:|---:|---:|---:|---:|']
    for k,v in totals.items(): md.append(f"| {k} | {v['inserted']:,} | {v['neverInserted']:,} ({v['neverInsertedPct']}%) | {v['arrived']:,} | {v['unfinishedOfScheduled']:,} | {v['teleports']:,} | {v['meanTripTimeSeconds']:.1f} |")
    md += ['', '## Link measurements','', 'Peak measurements aggregate SUMO `sampledSeconds` exposure across the same 06:30–08:30 simulation window. Speeds are exposure-weighted. Published values come from retained packed production edge data; rerun values come directly from SUMO edgeData. The original-lane control uses the same future route file, seed 367 and SUMO settings as the corrected-lane run. The two diagnostic seeds are shown separately; production release statistics remain the official site results.', '', '| Location / SUMO edge | Length | Published baseline → 3,725-home (mph) | Corrected lane: seed 367 baseline → future (mph) | Corrected lane: seed 368 baseline → future (mph) | Original-lane future seed 367 (mph) | Lane effect, corrected − original (mph) |', '|---|---:|---:|---:|---:|---:|---:|']
    for c in cases:
      p=c['published']; s367=c['fullContextCorrectedLane']['367']; s368=c['fullContextCorrectedLane']['368']
      def fmt(a,b):return 'insufficient' if not a or not b else f"{a['mph']:.2f} → {b['mph']:.2f} ({b['mph']-a['mph']:+.2f})"
      o=c['fullContextOriginalLaneFutureSeed367']; original=f"{o['mph']:.2f}" if o else 'insufficient'
      lane_effect=f"{c['laneCorrectionEffectMph']:+.2f}" if c['laneCorrectionEffectMph'] is not None else 'insufficient'
      md.append(f"| {c['label']} (`{c['edgeId']}`) | {c['lengthM']} m | {fmt(p['baseline'],p['future3725'])} | {fmt(s367['baseline'],s367['future3725'])} | {fmt(s368['baseline'],s368['future3725'])} | {original} | {lane_effect} |")
    md += ['', '## Findings and limits','', '- The East Trimble 6 m link still shows about a 56–58 mph baseline/future difference in both rerun seeds after correction. Baseline exposure is only 392–394 vehicle-seconds over two hours versus 4,663–6,412 seconds in the future. This is low-exposure on a very short link, so it is not a reliable estimate of a traveler’s speed change. The adjacent 188 m link remains slow in both future runs, indicating that a queue persists on the approach.',
      '- Several large changes are seed-sensitive: Donohoe Street changes by −46.22 mph in seed 367 but +0.05 mph in seed 368; Lean Avenue changes by −37.87 mph versus +42.47 mph. These edge impacts are not robust to the two tested seeds.',
      '- The East Trimble permission correction is verified as the sole top-level change in the candidate SUMO network. An original-lane control used the same future routes, seed and configuration; it isolates the effect of this lane edit on measured links. On the 188 m East Trimble segment, future speed is 8.85 mph with corrected lane permission versus 20.64 mph in the original-lane control (−11.79 mph). The correction therefore reduces modeled capacity on this local approach in this run; it does not remove the queue. Network-wide summaries are close, but no full regional set of edge outputs was collected for a regional correction claim. The candidate was not promoted into public production outputs.',
      '- Cropped boundary-replay subnetworks failed to preserve important full-context queue behavior, so their results are excluded from housing-impact interpretation. Full-network-context measurements are used for the comparison above.',
      '- OSM has no posted speed limits for some reviewed local streets; the inherited 80 km/h conversion default is not an observed limit. Retained data did not contain authoritative local posted-speed or signal/ramp-meter timing plans. These were not guessed.',
      '- No matched real-world detector data was found for the exact reviewed links and time interval. These are educational model diagnostics, not calibration or significance testing.',
      '- Details and full numeric records: `research/diagnostics/local-traffic-reruns.json`. Reproduction uses the ignored retained inputs under `simulation/work/local-diagnostics`; no simulations are silently merged into public playback.','']
    (ROOT/'research/diagnostics/local-traffic-reruns.md').write_text('\n'.join(md))
    print(json.dumps({'json':str(target),'markdown':str(ROOT/'research/diagnostics/local-traffic-reruns.md'),'cases':len(cases),'runs':len(totals)},indent=2))
if __name__=='__main__': main()
