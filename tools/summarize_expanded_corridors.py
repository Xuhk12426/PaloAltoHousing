"""Fixed candidate directional screenline edge summaries (not unique corridor trips)."""
import argparse,json,math,xml.etree.ElementTree as E
from pathlib import Path
R=Path(__file__).resolve().parents[1];parser=argparse.ArgumentParser();parser.add_argument('--edges',type=Path,default=R/'simulation/work/expanded-am-0/edges.xml');parser.add_argument('--output',type=Path,default=R/'research/diagnostics/expanded-am-corridors.json');args=parser.parse_args();n=json.loads((R/'data/processed/expanded-network.json').read_text());ids=json.loads((R/'simulation/work/expanded-edge-ids.json').read_text()); specs=[('US 101 · Palo Alto','US‑101',-122.1138,37.44,'NS'),('I-280 · Los Altos Hills','I‑280',-122.142,37.378,'NS'),('I-880 · South Fremont','I‑880',-121.928,37.468,'NS'),('SR 237 · Sunnyvale','SR‑237',-122.009,37.406,'EW'),('SR 84 · Dumbarton Bridge','SR‑84',-122.119,37.506,'EW'),('CA 85 · Sunnyvale','CA 85',-122.065,37.365,'NS')]
chosen={}
for label,name,x,y,axis in specs:
 for direction in (-1,1):
  best=None
  for i,e in enumerate(n['edges']):
   if n['names'][e[0]]!=name or e[3]<30:continue
   q=e[-1]; coords=[(n['origin'][0]+q[j]/n['scale'],n['origin'][1]+q[j+1]/n['scale']) for j in range(0,len(q),2)]
   delta=(coords[-1][1]-coords[0][1]) if axis=='NS' else (coords[-1][0]-coords[0][0])
   if delta*direction<=0:continue
   d=min(math.hypot((a-x)*.794,b-y) for a,b in coords)
   if best is None or d<best[0]:best=(d,i,coords)
  if best:
   d,i,c=best;tag=('Northbound' if direction>0 else 'Southbound') if axis=='NS' else ('Eastbound' if direction>0 else 'Westbound')
   chosen[ids[i]]={'label':label,'route':name,'direction':tag,'edge':ids[i],'lengthMeters':n['edges'][i][3],'anchor':list(c[len(c)//2]),'approxDistanceFromTargetMeters':round(d*111000),'vehicleSeconds':0.0,'distanceMeters':0.0,'entries':0,'starts':0,'intervals':[]}
for _,iv in E.iterparse(args.edges,events=['end']):
 if iv.tag=='interval':
  for e in iv:
   if e.get('id') not in chosen:continue
   r=chosen[e.get('id')];s=float(e.get('sampledSeconds','0'));v=float(e.get('speed','0'));en=int(e.get('entered','0'));dep=int(e.get('departed','0'));r['vehicleSeconds']+=s;r['distanceMeters']+=s*v;r['entries']+=en;r['starts']+=dep;r['intervals'].append({'start':float(iv.get('begin')),'vehicleSeconds':s,'meanSpeedMph':round(v*2.236936,2),'entries':en,'starts':dep})
  iv.clear()
for r in chosen.values():
 r['meanSpeedMph']=round(r['distanceMeters']/max(r['vehicleSeconds'],1)*2.236936,2);r['entriesPlusStarts']=r['entries']+r['starts'];r['screenlineCaveat']='Single directed SUMO edge near the target; entries plus starts across the configured peak, not unique corridor travelers. No observed calibration.'
output={'measurementWindow':'1800–9000 seconds, 8 intervals of 900 seconds','corridors':list(chosen.values())};p=args.output;p.write_text(json.dumps(output,indent=2)+'\n');print(json.dumps([{k:r[k] for k in ('label','direction','edge','meanSpeedMph','entriesPlusStarts','vehicleSeconds','approxDistanceFromTargetMeters')} for r in chosen.values()],indent=2))
