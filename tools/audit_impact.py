"""Audit the published directional edge measurements without changing simulation results."""
import base64
import gzip
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
network = json.loads((ROOT / 'data/processed/network.json').read_text())

def read_scenario(name):
    scenario = json.loads((ROOT / f'data/processed/playback/{name}.json').read_text())
    data = gzip.decompress(base64.b64decode(scenario['edgeData']))
    offset = 0
    bins = []
    for start in scenario['times']:
        count = struct.unpack_from('<H', data, offset)[0]
        offset += 2
        rows = {}
        for _ in range(count):
            edge, seconds, speed, entered, departed = struct.unpack_from('<HIHII', data, offset)
            offset += 16
            rows[edge] = (seconds, speed, entered, departed)
        bins.append(rows)
    assert offset == len(data)
    return scenario, bins

a, before = read_scenario('am-0')
b, after = read_scenario('am-100')
records = []
for edge in before[3].keys() & after[3].keys():
    av, bv = before[3][edge], after[3][edge]
    if av[2] + av[3] < 5 or bv[2] + bv[3] < 5:
        continue
    difference = (bv[1] - av[1]) / 10 * .621371
    if abs(difference) < 20:
        continue
    name, road_class, limit, length, coords = network['edges'][edge]
    def peak(bins):
        rows = [row[edge] for row in bins if edge in row]
        seconds = sum(row[0] for row in rows)
        return round(sum(row[0] * row[1] for row in rows) / seconds / 10 * .621371, 2) if seconds else None
    records.append({'edgeIndex': edge, 'name': network['names'][name], 'class': road_class,
        'lengthM': length, 'speedLimitMph': round(limit*.621371,2),
        'longitude': round(network['origin'][0]+coords[0]/network['scale'],5),
        'latitude': round(network['origin'][1]+coords[1]/network['scale'],5),
        'baselineMph': round(av[1]/10*.621371,2), 'futureMph': round(bv[1]/10*.621371,2),
        'deltaMph': round(difference,2), 'baselineExposureSeconds': av[0],
        'futureExposureSeconds': bv[0], 'baselineEntriesStarts': av[2]+av[3],
        'futureEntriesStarts': bv[2]+bv[3], 'displayEligible': av[0] > 0 and bv[0] > 0, 'baselinePeakMph': peak(before), 'futurePeakMph': peak(after),
        'previousDeltaMph': round((after[2][edge][1]-before[2][edge][1])/10*.621371,2) if edge in before[2] and edge in after[2] else None,
        'nextDeltaMph': round((after[4][edge][1]-before[4][edge][1])/10*.621371,2) if edge in before[4] and edge in after[4] else None})
records.sort(key=lambda r: abs(r['deltaMph']), reverse=True)
out = {'source': 'retained packed SUMO edge output, not original XML', 'period': '7:15–7:30 AM',
       'speedPrecisionMph': .0621371, 'baselineMetrics': a['metrics'], 'futureMetrics': b['metrics'],
       'countOver20Mph': len(records), 'edges': records}
(ROOT/'research/diagnostics/impact-0726.json').write_text(json.dumps(out,indent=2)+'\n')
print('edges over 20 mph:',len(records))
for r in records[:12]: print(r)
