"""Summarize reconstructed SUMO runs and all origin insertion backlogs."""
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'simulation/work'

def elements(path, tag):
    events = ET.iterparse(path, events=('start', 'end'))
    _, root = next(events)
    for event, elem in events:
        if event == 'end' and elem.tag == tag:
            yield elem
            root.remove(elem)

def summarize(name):
    path = WORK / name
    inserted = set()
    arrived = 0
    for elem in elements(path / 'trips.xml', 'tripinfo'):
        if float(elem.get('depart', '-1')) >= 0:
            inserted.add(elem.get('id'))
            arrived += float(elem.get('arrival', '-1')) >= 0
    queued, scheduled = Counter(), Counter()
    routed = 0
    route_path = (WORK / 'audit-baseline' / 'routes.xml') if name == 'audit-clearance' else path / 'routes.xml'
    for vehicle in elements(route_path, 'vehicle'):
        route = vehicle.find('route')
        if route is None:
            continue
        origin = route.get('edges').split()[0]
        scheduled[origin] += 1
        routed += 1
        if vehicle.get('id') not in inserted:
            queued[origin] += 1
    final = None
    # Consume each summary before clearing the element.
    for step in elements(path / 'summary.xml', 'step'):
        final = dict(step.attrib)
    return {'scenario': name, 'routed': routed, 'inserted': len(inserted),
            'arrived': arrived, 'unfinished': len(inserted)-arrived,
            'neverInserted': sum(queued.values()), 'summaryLastStep': final,
            'originQueues': [{'edge': edge, 'queued': n, 'routedFromEdge': scheduled[edge]} for edge,n in queued.most_common()]}

results = [summarize(name) for name in ('audit-baseline', 'audit-upstream', 'audit-clearance')]
(ROOT / 'research/diagnostics/gateway-test-results.json').write_text(json.dumps(results, indent=2)+'\n')
for result in results:
    print(result['scenario'], {k:result[k] for k in ('routed','inserted','arrived','unfinished','neverInserted')}, flush=True)
