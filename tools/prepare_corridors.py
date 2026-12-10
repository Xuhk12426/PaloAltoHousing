"""Calculate corridor statistics from full SUMO edge measures."""
from collections import defaultdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from acquire_data import ROOT

PROCESSED=ROOT/'data/processed'
WORK=ROOT/'simulation/work'

def main():
    network=json.loads((PROCESSED/'network.json').read_text())
    edge_ids=json.loads((WORK/'region-edge-ids.json').read_text())
    corridors=json.loads((ROOT/'research/corridors.json').read_text())
    lookup=defaultdict(list)
    for i,c in enumerate(corridors):
        ids=c['edges']
        if not ids:
            origin,scale=network['origin'][0],network['scale']
            x=c['near'][0]
            ids=[j for j,e in enumerate(network['edges']) if network['names'][e[0]]==c['route'] and
                 x-.009<min(e[4][::2])/scale+origin and max(e[4][::2])/scale+origin<x+.009]
        for index in ids:lookup[edge_ids[index]].append(i)
    for path in sorted(WORK.glob('*am-*'))+sorted(WORK.glob('*pm-*')):
        source=path/'edges.xml'
        matched=path.name.startswith('matched-')
        target=PROCESSED/('matched' if matched else '')/(path.name.removeprefix('matched-')+'.json')
        if not target.exists() or not source.exists():continue
        results=[dict(time=0,meters=0,entries=0) for _ in corridors]
        for _,e in ET.iterparse(source,events=['end']):
            if e.tag=='edge':
                for i in lookup.get(e.get('id'),[]):
                    exposure=float(e.get('sampledSeconds','0'))
                    results[i]['time']+=exposure
                    results[i]['meters']+=exposure*float(e.get('speed','0'))
                    results[i]['entries']+=int(e.get('entered','0'))+int(e.get('departed','0'))
                e.clear()
        metrics=[]
        for c,r in zip(corridors,results):
            metrics.append({'mph':round(r['meters']/r['time']*2.236936,2) if r['time'] else None,
                'entries':r['entries'] if c['edges'] else None})
        run=json.loads(target.read_text())
        run['corridors']=metrics
        temp=target.with_suffix('.corridors.tmp')
        temp.write_text(json.dumps(run,separators=(',',':')))
        temp.replace(target)

if __name__=='__main__': main()
