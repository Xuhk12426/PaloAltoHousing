"""Find shared downstream edges of queued routes and their measured congestion."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'simulation/work'
BASE = WORK/'audit-baseline'

def stream(path, tag):
    events = ET.iterparse(path, events=('start','end'))
    _, root = next(events)
    for event, el in events:
        if event == 'end' and el.tag == tag:
            yield el
            root.remove(el)

inserted = {e.get('id') for e in stream(BASE/'trips.xml','tripinfo') if float(e.get('depart')) >= 0}
origins = defaultdict(Counter)
departures = defaultdict(Counter)
for v in stream(BASE/'routes.xml','vehicle'):
    route = v.find('route').get('edges').split()
    departures[route[0]][int(float(v.get('depart')))//300*300] += 1
    if v.get('id') not in inserted:
        origins[route[0]].update(dict.fromkeys(route[1:],1))

report = {}
for folder in ('audit-structure-control',):
    path = WORK/folder/'edges.xml'
    if not path.exists():
        continue
    queues = defaultdict(list)
    for interval in stream(path,'interval'):
        for e in interval:
            speed = float(e.get('speed','0'))
            exposure = float(e.get('sampledSeconds','0'))
            if speed <= 2 and exposure >= 300:
                queues[e.get('id')].append([float(interval.get('begin')),speed,exposure,
                    float(e.get('density','0')),float(e.get('occupancy','0')),int(e.get('entered','0'))])
    report[folder] = [{
        'origin': origin, 'departuresPerFiveMinutes': dict(departures[origin]),
        'originSlowBins': queues.get(origin,[]),
        'sharedSlowDownstream': [
            {'edge': edge, 'queuedRoutesUsingEdge': count, 'slowBins': queues[edge]}
            for edge,count in counts.most_common() if edge in queues
        ][:8],
    } for origin,counts in origins.items()]
(ROOT/'research/diagnostics/downstream-queue-trace.json').write_text(json.dumps(report,separators=(',',':'))+'\n')
