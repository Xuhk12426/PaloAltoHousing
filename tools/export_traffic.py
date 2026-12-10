"""Aggregate whole-network measurements and pack sampled FCD positions."""
import base64
import gzip
import json
import math
import re
import struct
import xml.etree.ElementTree as ET

from acquire_data import ROOT

PROCESSED=ROOT/'data/processed'
ORIGIN=(-122.40,37.15)
SCALE=85000

def point(x,y):
    return [round((x-ORIGIN[0])*SCALE),round((y-ORIGIN[1])*SCALE)]

def put(path,data):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,separators=(',',':'),ensure_ascii=False))
    temp.replace(path)

def pack(raw):
    return base64.b64encode(gzip.compress(raw,compresslevel=6,mtime=0)).decode()

def names_from_osm(path):
    names={}
    for _,w in ET.iterparse(path,events=['end']):
        if w.tag=='way':
            attrs={t.get('k'):t.get('v') for t in w.findall('tag')}
            names[w.get('id')]=(attrs.get('name',''),attrs.get('ref',''))
            w.clear()
        elif w.tag in ('node','relation'):
            w.clear()
    return names

def export_network(net,name):
    path=PROCESSED/('network.json' if name=='region' else 'smoke-network.json')
    names=names_from_osm(ROOT/f'simulation/work/{name}.osm')
    classes=['residential','tertiary','secondary','primary','trunk','motorway']
    labels=[]
    table={}
    out=[]
    ids=[]
    for e in net.getEdges():
        if not e.allows('passenger'): continue
        id=e.getID()
        base=re.match(r'^-?(\d+)',id)
        title,ref=names.get(base[1] if base else '',('', ''))
        name_key=title or e.getName() or ref
        if ref and ref.replace(' ','') in ('US101','I280','I880','CA237','CA84','CA82'):
            name_key=ref.replace('CA','SR').replace(' ','‑')
        if name_key not in table:
            table[name_key]=len(labels)
            labels.append(name_key)
        cls=e.getType().split('.')[-1].removesuffix('_link')
        coords=[v for p in e.getShape() for v in point(*net.convertXY2LonLat(*p))]
        if len(coords)<4: continue
        out.append([table[name_key],classes.index(cls) if cls in classes else 0,round(e.getSpeed()*3.6),round(e.getLength()),coords])
        ids.append(id)
    put(path,{'origin':ORIGIN,'scale':SCALE,'names':labels,'edges':out})
    put(ROOT/f'simulation/work/{name}-edge-ids.json',ids)

def export_run(path,allocation,cfg,requested,elapsed):
    prefix='smoke' if path.name=='smoke' else 'region'
    index={i:n for n,i in enumerate(json.loads((path.parent/f'{prefix}-edge-ids.json').read_text()))}
    sampled={}
    binary=bytearray()
    frames=0
    with gzip.open(path/'vehicles.xml.gz') as raw:
        for _,el in ET.iterparse(raw,events=['end']):
            if el.tag!='timestep': continue
            t=int(float(el.get('time')))
            if cfg['warmup']<=t<=cfg['windowEnd']:
                frame=[]
                for v in el:
                    x,y=point(float(v.get('x')),float(v.get('y')))
                    if 0<=x<=65535 and 0<=y<=65535:
                        id=sampled.setdefault(v.get('id'),len(sampled))
                        frame.append((id,x,y))
                frame.sort()
                binary.extend(struct.pack('<H',len(frame)))
                for p in frame: binary.extend(struct.pack('<HHH',*p))
                frames+=1
            el.clear()
    intervals=[]
    sample_sum=distance=0
    edge_data=bytearray()
    for _,el in ET.iterparse(path/'edges.xml',events=['end']):
        if el.tag!='interval': continue
        rows=[]
        for e in el:
            id=index.get(e.get('id'))
            if id is None: continue
            seconds=float(e.get('sampledSeconds','0'))
            speed=float(e.get('speed','0'))
            entered=int(e.get('entered','0'))
            departed=int(e.get('departed','0'))
            sample_sum+=seconds
            distance+=seconds*speed
            # Keep throughput and speed wherever SUMO measured a positive vehicle exposure.
            if seconds>0:
                rows.append((id,min(65535,round(seconds)),max(0,round(speed*36)),entered,departed))
        edge_data.extend(struct.pack('<H',len(rows)))
        for row in rows:edge_data.extend(struct.pack('<HHHHH',*row))
        intervals.append(int(float(el.get('begin'))))
        el.clear()
    completed=running=0
    duration=route_length=time_loss=0
    for _,el in ET.iterparse(path/'trips-out.xml',events=['end']):
        if el.tag!='tripinfo': continue
        dep=float(el.get('depart','-1'))
        arr=float(el.get('arrival','-1'))
        if dep>=0 and arr<0: running+=1
        if arr>=0:
            completed+=1
            duration+=float(el.get('duration'))
            route_length+=float(el.get('routeLength'))
            time_loss+=float(el.get('timeLoss'))
        el.clear()
    status=ET.parse(path/'summary.xml').getroot()[-1].attrib
    teleport_log=(path/'sumo.log').read_text()
    teleports=len(re.findall('Teleporting vehicle',teleport_log))
    router_log=(path/'router.log').read_text()
    router_count=sum(1 for _,e in ET.iterparse(path/'routes.xml',events=['end']) if e.tag=='vehicle')
    result={'id':path.name.removeprefix('matched-'),
        'gatewayMethod':'reference-matched' if path.name.startswith('matched-') else 'nearest directional','allocation':allocation,'first':cfg['warmup'],'last':cfg['windowEnd'],
        'interval':cfg['interval'],'times':intervals,'stride':cfg['sampleSeconds'],'frames':frames,
        'fcd':pack(binary),'edgeData':pack(edge_data),
        'metrics':{'scheduled':requested,'routed':router_count,'departed':completed+running,'arrived':completed,
         'unfinished':running,'neverInserted':router_count-completed-running,'routingFailures':requested-router_count,
         'teleports':teleports,'meanTripMins':round(duration/max(completed,1)/60,2),
         'meanTripMiles':round(route_length/max(completed,1)/1609.344,2),
         'meanDelayMins':round(time_loss/max(completed,1)/60,2),
         'vmt':round(distance/1609.344,1),'vht':round(sample_sum/3600,1),
         'speedMph':round(distance/max(sample_sum,1)*2.236936,2),'elapsedSeconds':round(elapsed,1)}}
    assert frames==(cfg['windowEnd']-cfg['warmup'])//cfg['sampleSeconds']+1 and len(sampled)>0 and completed>0 and len(intervals)==(cfg['windowEnd']-cfg['warmup'])//cfg['interval'] and math.isfinite(distance)
    dest=PROCESSED/'matched' if path.name.startswith('matched-') else PROCESSED
    dest.mkdir(exist_ok=True)
    put(dest/f"{result['id']}.json",result)
    put(path/'checkpoint.json',{'sumoSummary':status,'result':result['metrics'],'settings':cfg})
    print(path.name,result['metrics'],flush=True)
