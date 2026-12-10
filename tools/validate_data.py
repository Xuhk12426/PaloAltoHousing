"""Audit project invariants and the paired simulation export before delivery."""
import argparse
import base64
import gzip
import json
import re
import struct
from pathlib import Path
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely import STRtree

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--matched-gateways',action='store_true')
args=parser.parse_args()
DATA=ROOT/'data/processed'
def load(p):return json.loads(p.read_text())
h=load(DATA/'housing.json')
projects=h['projects']
assert len(projects)==len({p['id'] for p in projects})
assert len(projects)==len({tuple(p['coordinates']) for p in projects})
assert sum(r['applications'] for r in h['annual'])==4119
assert sum(r['completed'] for r in h['annual'])==503
assert h['rhna']==6086
assert h['dashboard']['cards']['active']==3951
assert h['dashboard']['cards']['completed']==338
boundary=unary_union([Polygon(r).buffer(0) for r in h['boundary']])
for p in projects:
    assert p['links'] and p['gross']>0
    assert 0<=(p['restricted'] or 0)<=p['gross']
    assert 0<=(p['net'] or 0)<=p['gross']
    assert p['scenarioUnits'] in (0,p['net']) or (p['id']=='ac3c4501' and p['scenarioUnits']==129 and p['net']==130)
    assert all(a['url'].startswith('https://') for a in p['links'])
    assert boundary.buffer(.00045).covers(Point(p['coordinates'])),p['name']
n=load(DATA/'network.json')
assert len(n['edges'])>10000 and len(n['edges'])<65536
for s in load(ROOT/'research/corridors.json'):
    assert all(n['names'][n['edges'][i][0]]==s['route'] for i in s['edges']),s
def line_shape(row):
    xy=row[-1]
    lon,lat=n['origin']
    s=n['scale']
    return LineString([(lon+x/s,lat+y/s) for x,y in zip(xy[::2],xy[1::2])])
tree=STRtree([line_shape(e) for e in n['edges']])
report={}
release=load(ROOT/'simulation/release.json')
directory=DATA/('matched' if args.matched_gateways else release['scenarioDirectory'])
for p in sorted(directory.glob('*.json')):
    if not re.fullmatch(r'(am|pm)-\d+\.json',p.name):continue
    run=load(p)
    assert run['frames']==(run['last']-run['first'])//run['stride']+1
    assert len(run['times'])==(run['last']-run['first'])//run['interval']
    fcd=gzip.decompress(base64.b64decode(run['fcd']))
    buf=memoryview(fcd);offset=0;points=0
    distances=[]
    for _ in range(run['frames']):
        size=struct.unpack_from('<H',buf,offset)[0];offset+=2
        last=-1
        for j,(ident,x,y) in enumerate(struct.iter_unpack('<HHH',buf[offset:offset+size*6])):
            assert ident>last
            assert -122.30<=n['origin'][0]+x/n['scale']<=-121.83
            assert 37.24<=n['origin'][1]+y/n['scale']<=37.58
            if j==0:
                pos=Point(n['origin'][0]+x/n['scale'],n['origin'][1]+y/n['scale'])
                distances.append(tree.geometries[tree.nearest(pos)].distance(pos)*95000)
            last=ident
        points+=size;offset+=size*6
    assert offset==len(fcd) and points>0
    measures=gzip.decompress(base64.b64decode(run['edgeData']))
    offset=0
    for _ in run['times']:
        size=struct.unpack_from('<H',measures,offset)[0];offset+=2
        for ident,seconds,speed,entered,departed in struct.iter_unpack('<HHHHH',measures[offset:offset+size*10]):
            assert ident<len(n['edges']) and speed<2500
        offset+=size*10
    assert offset==len(measures)
    m=run['metrics']
    assert m['routed']==m['scheduled']-m['routingFailures']
    assert m['departed']==m['arrived']+m['unfinished']
    assert m['routed']==m['departed']+m['neverInserted']
    assert m['arrived']>0 and m['vmt']>0
    assert sum(units for _,units in run['allocation']['projects'])==run['allocation']['units']
    assert sum(d<35 for d in distances)/len(distances)>.93
    report[run['id']]=dict(m,positionSamples=points,medianSampleDistanceToRoadM=round(sorted(distances)[len(distances)//2],1),homes=run['allocation']['units'])
print(json.dumps({'housing':len(projects),'roads':len(n['edges']),'scenarios':report},indent=2))
