"""Read full SUMO measurements for sensitivity runs without position recording."""
from collections import defaultdict
import json
import re
from prepare_resident_insights import children
from expanded_release import expanded_corridors


def summarize(path, allocation, cfg):
    ids = json.loads((path.parent/'expanded-edge-ids.json').read_text())
    probes = {ids[edge]: (corridor['label'], direction)
              for corridor in expanded_corridors()
              for edge,direction in zip(corridor['edges'],corridor['directions'])}
    accepted = set(ids)
    sampled = meters = 0
    measurements = defaultdict(lambda: [0,0,0])
    with (path/'edges.xml').open('rb') as stream:
        for interval in children(stream):
            for edge in interval:
                ident = edge.get('id')
                if ident not in accepted:
                    continue
                exposure = float(edge.get('sampledSeconds','0'))
                distance = exposure*float(edge.get('speed','0'))
                sampled += exposure
                meters += distance
                if ident in probes:
                    v = measurements[ident]
                    v[0] += int(edge.get('entered','0'))
                    v[1] += exposure
                    v[2] += distance
    arrived = inserted = 0
    duration = 0.0
    with (path/'trips-out.xml').open('rb') as stream:
        for record in children(stream):
            inserted += float(record.get('depart','-1'))>=0
            if float(record.get('arrival','-1'))>=0:
                arrived += 1
                duration += float(record.get('duration','0'))
    with (path/'routes.xml').open('rb') as stream:
        routed = sum(record.tag=='vehicle' for record in children(stream))
    return {'allocation':allocation,'settings':cfg,
            'metrics':{'scheduled':allocation['scheduledTripsAfter'],'routed':routed,
                       'routingFailures':allocation['scheduledTripsAfter']-routed,
                       'departed':inserted,'arrived':arrived,'unfinished':inserted-arrived,
                       'neverInserted':routed-inserted,'meanTripMins':round(duration/max(arrived,1)/60,2),
                       'teleports':len(re.findall('Teleporting vehicle',(path/'sumo.log').read_text())),
                       'vht':round(sampled/3600,1),'vmt':round(meters/1609.344,1)},
            'probes':[{'road':probes[i][0],'direction':probes[i][1],'entries':v[0],
                       'mph':round(v[2]/max(v[1],1)*2.236936,2)} for i,v in measurements.items()]}
