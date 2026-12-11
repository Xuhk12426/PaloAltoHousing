"""Test mapped OSM ramps and available restrictions against the retained demand."""
import argparse
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from run_simulations import WORK, CONFIG, command
from route_cache import cache_routes

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--restrictions', type=Path)
    parser.add_argument('--mapped-ramps-only', action='store_true')
    args = parser.parse_args()
    path = WORK / ('audit-structure' if args.mapped_ramps_only else 'audit-restrictions')
    path.mkdir(exist_ok=True)
    reference = WORK / 'audit-baseline' / 'routes.xml'
    osm = ET.parse(WORK / 'region.osm')
    root = osm.getroot()
    kept = {(element.tag, element.get('id')) for element in root}
    restored = 0
    if args.restrictions:
        for relation in ET.parse(args.restrictions).getroot().findall('relation'):
            if all((member.get('type'), member.get('ref')) in kept for member in relation.findall('member')):
                root.append(relation)
                restored += 1
    osm.write(path / 'network.osm', encoding='utf-8')
    print('Complete restriction relations restored:', restored, flush=True)
    net = path / 'network.net.xml'
    command(['netconvert', '--osm-files', str(path/'network.osm'), '-o', str(net),
             '--keep-edges.by-vclass', 'passenger', '--geometry.remove', 'true',
             '--ramps.guess', 'false' if args.mapped_ramps_only else 'true', '--tls.join', 'true', '--remove-edges.isolated', 'true',
             '--output.street-names', 'true', '--precision', '4'], path/'netconvert.log')
    rows = []
    origin_counts = Counter()
    for vehicle in ET.parse(reference).getroot().findall('vehicle'):
        edges = vehicle.find('route').get('edges').split()
        rows.append((float(vehicle.get('depart')), edges[0], edges[-1]))
        origin_counts[edges[0]] += 1
    print('Retained departures:', len(rows), 'distinct starting edges:',len(origin_counts),flush=True)
    cache_routes(path, str(net), rows, CONFIG['seed'], command)
    routed = sum(e.tag == 'vehicle' for _,e in ET.iterparse(path/'routes.xml',events=('end',)))
    print('Routed:',routed, 'lost:',len(rows)-routed,flush=True)
    if routed != len(rows):
        raise RuntimeError('Structural candidate lost routed trips. Preserve the routing evidence and reject it.')
    measures = ET.Element('additional')
    ET.SubElement(measures, 'edgeData', id='structure', period='300', file='edges.xml',
                  excludeEmpty='true', withInternal='false')
    ET.ElementTree(measures).write(path/'measures.add.xml')
    command(['sumo','-n',str(net),'-r',str(path/'routes.xml'),'-a',str(path/'measures.add.xml'),
             '--end','9900','--seed',str(CONFIG['seed']),'--no-step-log','true',
             '--time-to-teleport','600','--max-depart-delay','-1',
             '--mesosim','true','--meso-interpolate-pos','true','--meso-junction-control','true',
             '--meso-junction-control.limited','true','--meso-tls-penalty','1',
             '--tripinfo-output',str(path/'trips.xml'),'--tripinfo-output.write-unfinished','true',
             '--summary-output',str(path/'summary.xml'),'--summary-output.period','60'],path/'sumo.log')

if __name__ == '__main__':
    main()
