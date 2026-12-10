"""Locate the demand that was still waiting to enter the network at stop time."""
from collections import Counter
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'simulation/work'
def freeze(path,tag):
    events=ET.iterparse(path,events=('start','end'))
    _,root=next(events)
    for event,e in events:
        if event=='end' and e.tag==tag:
            yield e
            root.remove(e)

def main(name):
    path=WORK/name
    inserted={e.get('id') for e in freeze(path/'trips-out.xml','tripinfo') if float(e.get('depart','-1'))>=0}
    missed=Counter()
    for v in freeze(path/'routes.xml','vehicle'):
        if v.get('id') not in inserted:
            missed[v.find('route').get('edges').split(' ',1)[0]]+=1
    ids=json.loads((WORK/'region-edge-ids.json').read_text())
    network=json.loads((ROOT/'data/processed/network.json').read_text())
    idx={edge:i for i,edge in enumerate(ids)}
    leaders=[]
    for edge,n in missed.most_common(15):
        ref,cls,speed,length,coords=network['edges'][idx[edge]]
        x,y=[v/network['scale']+o for v,o in zip(coords,network['origin'])]
        leaders.append({'edge':edge,'name':network['names'][ref],'queued':n,'lengthM':length,'lon':round(x,5),'lat':round(y,5)})
    report={'scenario':name,'totalQueued':sum(missed.values()),'uniqueOriginEdges':len(missed),'largestQueues':leaders}
    (ROOT/f'research/{name}-queue-diagnostic.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else 'am-0')
