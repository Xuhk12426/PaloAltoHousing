"""Compare paired SUMO trip IDs and publish only aggregate morning statistics."""
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import re
from statistics import mean, median
import subprocess

from shapely.geometry import Point, shape
from expanded_release import DATA, ROOT, read
from prepare_resident_insights import children


def trips(path):
    finished = {}
    departed = 0
    with gzip.open(path, 'rb') as stream:
        for item in children(stream):
            if item.tag != 'tripinfo':
                continue
            if float(item.get('depart')) < 0:
                continue
            departed += 1
            if float(item.get('arrival')) >= 0:
                finished[int(item.get('id'))] = (float(item.get('duration')), float(item.get('arrival')))
    return departed, finished


def teleported(path):
    open_log = gzip.open if path.suffix == '.gz' else Path.open
    with open_log(path, 'rt') as stream:
        return {int(match[1]) for line in stream if (match := re.search(r"Teleporting vehicle '(\d+)'",line))}


def main():
    folder = ROOT/'simulation/work/commute-cohort-am-100'
    source = DATA/'diagnostics/expanded-tls-sensitivity'
    before_departed, before = trips(source/'trips-out.xml.gz')
    after_departed, after = trips(folder/'trips.xml.gz')
    for sid, departed, arrived in [('am-0',before_departed,before),('am-100',after_departed,after)]:
        metrics = read(DATA/'expanded-playback'/f'{sid}.json')['metrics']
        actual = (departed,len(arrived),round(mean(t[0] for t in arrived.values())/60,2))
        expected = (metrics['departed'],metrics['arrived'],metrics['meanTripMins'])
        if actual != expected:
            raise ValueError(f'Rerun did not reproduce published trip metrics: {sid}, {actual}, {expected}')
    skip = teleported(source/'sumo.log.gz') | teleported(folder/'sumo.log')
    moved = set(read(folder/'changed-ids.json'))
    with gzip.open(DATA/'diagnostics/expanded-baseline-demand.json.gz','rt') as stream:
        rows = sorted(json.load(stream)['rows'],key=lambda row:row[0])
    if (set(before)|set(after))-set(range(len(rows))):
        raise ValueError('Paired trip IDs do not match the scheduled roster')

    # Public TIGER place polygons identify the municipality containing a tract representative point.
    # OGR reads the cached, dated Census ZIP directly. No individual locations are published.
    places = ROOT/'data/cache/census-places.zip'
    source_name = '/vsizip/'+str(places)
    raw = subprocess.check_output(['ogr2ogr','-f','GeoJSON','/vsistdout/',source_name,
                                   '-spat','-122.43','37.15','-121.66','37.66','-t_srs','EPSG:4326'])
    polygons = [(feature['properties']['NAME'],shape(feature['geometry'])) for feature in json.loads(raw)['features']]
    zones = read(DATA/'commutes-expanded.json')['zones']
    city = {key:next((name for name,polygon in polygons if polygon.covers(Point(coords))),None)
            for key,coords in zones.items() if len(coords)==2}
    groups = defaultdict(list)
    for ident,row in enumerate(rows):
        scheduled,_,_,home,work,purpose,_ = row
        if purpose != 'work' or not 1800 <= scheduled < 9000:
            continue
        groups['All modeled morning work trips'].append(ident)
        if ident in moved:
            groups['Work trips that changed home endpoint'].append(ident)
        elif work.endswith('P') and city.get(home) and city[home] != 'Palo Alto':
            groups[city[home]+' → Palo Alto'].append(ident)

    results = []
    for name, cohort in groups.items():
        complete = [ident for ident in cohort if ident in before and ident in after]
        pairs = [(before[ident][1]-rows[ident][0],after[ident][1]-rows[ident][0])
                 for ident in complete if ident not in skip]
        if len(pairs)<30:
            continue
        time = [b-a for a,b in pairs]
        result = {'name':name,'scheduled':len(cohort),'baselineCompleted':sum(i in before for i in cohort),
                  'futureCompleted':sum(i in after for i in cohort),
                  'beforeOnly':sum(i in before and i not in after for i in cohort),
                  'afterOnly':sum(i in after and i not in before for i in cohort),
                  'matched':len(pairs),'teleportExcluded':len(complete)-len(pairs),
                  'baselineMinutes':round(mean(a for a,_ in pairs)/60,3),
                  'futureMinutes':round(mean(b for _,b in pairs)/60,3),'medianChange':round(median(time)/60,3),
                  'thresholds':{str(t):{'faster':sum(d<=-60*t for d in time),'slower':sum(d>=60*t for d in time)}
                                for t in (1,3,5)}}
        results.append(result)
    output={'baseline':'am-0','future':'am-100','window':[1800,9000],
            'rerunCheck':'Departure count, completion count and mean completed-trip duration matched each production case.',
            'groups':sorted(results,key=lambda r:(not r['name'].startswith('All modeled'),-r['matched']))}
    (DATA/'resident-cohorts.json').write_text(json.dumps(output,separators=(',',':'))+'\n')
    print(*[(r['name'],r['matched'],r['baselineMinutes'],r['futureMinutes']) for r in output['groups']],sep='\n')


if __name__ == '__main__':
    main()
