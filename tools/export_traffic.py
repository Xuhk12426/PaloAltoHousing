"""Aggregate whole-network measurements and pack sampled FCD positions."""
import base64
import gzip
import hashlib
import json
import math
import re
import struct
from pathlib import Path
try:
    from lxml import etree as ET
except ImportError:  # stdlib fallback for a lightweight source-only setup
    import xml.etree.ElementTree as ET

from acquire_data import ROOT

PROCESSED=ROOT/'data/processed'
ORIGIN=(-122.40,37.15)
SCALE=85000
EXPANDED_ORIGIN=(-122.45,37.12)
EXPANDED_SCALE=75000

def coordinate_system(network_name='region'):
    return (EXPANDED_ORIGIN,EXPANDED_SCALE) if network_name=='expanded' else (ORIGIN,SCALE)

def point(x,y,network_name='region'):
    origin,scale=coordinate_system(network_name)
    return [round((x-origin[0])*scale),round((y-origin[1])*scale)]

def put(path,data):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,separators=(',',':'),ensure_ascii=False))
    temp.replace(path)

def pack(raw):
    return base64.b64encode(gzip.compress(raw,compresslevel=6,mtime=0)).decode()

def run_fingerprint(cfg,allocation,requested,network_path,route_path,coordinate_origin=ORIGIN,coordinate_scale=SCALE):
    def digest(path):
        with open(path,'rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()
    signature={'config':cfg,'allocation':allocation,'requestedTrips':requested,'formatVersion':2,'edgeFormatVersion':3,
        'coordinateOrigin':coordinate_origin,'coordinateScale':coordinate_scale,
        'networkSha256':digest(network_path),'routesSha256':digest(route_path)}
    return hashlib.sha256(json.dumps(signature,sort_keys=True,separators=(',',':')).encode()).hexdigest()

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
    path=PROCESSED/('network.json' if name=='region' else f'{name}-network.json')
    names=names_from_osm(ROOT/f'simulation/work/{name}.osm')
    classes=['residential','tertiary','secondary','primary','trunk','motorway']
    labels=[]
    table={}
    out=[]
    ids=[]
    origin,scale=coordinate_system(name)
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
        coords=[v for p in e.getShape() for v in point(*net.convertXY2LonLat(*p),name)]
        if len(coords)<4: continue
        out.append([table[name_key],classes.index(cls) if cls in classes else 0,round(e.getSpeed()*3.6),round(e.getLength()),coords])
        ids.append(id)
    put(path,{'origin':origin,'scale':scale,'names':labels,'edges':out})
    put(ROOT/f'simulation/work/{name}-edge-ids.json',ids)

def export_run(path,allocation,cfg,requested,elapsed,output_dir=None,network_name=None):
    prefix=network_name or ('smoke' if path.name=='smoke' else 'region')
    origin,scale=coordinate_system(prefix)
    index={i:n for n,i in enumerate(json.loads((path.parent/f'{prefix}-edge-ids.json').read_text()))}
    sampled={}
    binary=bytearray()
    dest=Path(output_dir) if output_dir else (PROCESSED/'matched' if path.name.startswith('matched-') else PROCESSED)
    dest.mkdir(exist_ok=True)
    sid=path.name.removeprefix('expanded-') if prefix=='expanded' else path.name.removeprefix('matched-')
    chunks=[]
    def flush_chunk():
        relative=f'fcd/{sid}/{len(chunks):04}.bin.gz'
        target=dest/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(gzip.compress(binary,compresslevel=5,mtime=0))
        first=sum(chunk['count'] for chunk in chunks)
        chunks.append({'path':relative,'first':first,'count':frames-first})
        binary.clear()
    frames=0; frame_counts=[]; discarded_positions=0
    with gzip.open(path/'vehicles.xml.gz') as raw:
        for _,el in ET.iterparse(raw,events=['end']):
            if el.tag!='timestep': continue
            t=int(float(el.get('time')))
            if cfg['warmup']<=t<=cfg['windowEnd']:
                frame=[]
                for v in el:
                    x,y=point(float(v.get('x')),float(v.get('y')),prefix)
                    if 0<=x<=65535 and 0<=y<=65535:
                        id=sampled.setdefault(v.get('id'),len(sampled))
                        frame.append((id,x,y))
                    else: discarded_positions+=1
                frame.sort()
                frame_counts.append(len(frame))
                if len(frame)>0xffffffff: raise OverflowError('frame vehicle count exceeds uint32')
                binary.extend(struct.pack('<I',len(frame)))
                for ident,x,y in frame:
                    if not 0<=ident<=0xffffffff: raise OverflowError(f'vehicle identifier out of range: {ident}')
                    if not 0<=x<=65535 or not 0<=y<=65535: raise OverflowError(f'coordinate out of range: {(x,y)}')
                    binary.extend(struct.pack('<IHH',ident,x,y))
                frames+=1
                if prefix=='expanded' and frames%60==0:flush_chunk()
            el.clear()
            if hasattr(el,'getprevious'):
                while el.getprevious() is not None:del el.getparent()[0]
    if prefix=='expanded' and binary:flush_chunk()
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
                rows.append((id,round(seconds),max(0,round(speed*36)),entered,departed))
        if len(rows)>0xffffffff: raise OverflowError('edge record count exceeds uint32')
        for edge_id,seconds,speed,entered,departed in rows:
            if not 0<=edge_id<=0xffffffff: raise OverflowError(f'edge index out of range: {edge_id}')
            if not 0<=seconds<=0xffffffff or not 0<=speed<=65535 or not 0<=entered<=0xffffffff or not 0<=departed<=0xffffffff:
                raise OverflowError(f'edge metric out of range: {(edge_id,seconds,speed,entered,departed)}')
        edge_data.extend(struct.pack('<I',len(rows)))
        for row in rows:edge_data.extend(struct.pack('<IIHII',*row))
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
    status=dict(ET.parse(path/'summary.xml').getroot()[-1].attrib)
    teleport_log=(path/'sumo.log').read_text()
    teleports=len(re.findall('Teleporting vehicle',teleport_log))
    router_log=(path/'router.log').read_text()
    router_count=sum(1 for _,e in ET.iterparse(path/'routes.xml',events=['end']) if e.tag=='vehicle')
    network_path=path.parent/f'{prefix}.net.xml'
    if not network_path.exists(): network_path=path.parent/f'{prefix}.net.xml.gz'
    fingerprint=run_fingerprint(cfg,allocation,requested,network_path,path/'routes.xml',origin,scale)
    result={'id':sid,'sourceFingerprint':fingerprint,
        'gatewayMethod':'reference-matched' if prefix=='expanded' or path.name.startswith('matched-') else 'nearest directional','allocation':allocation,'first':cfg['warmup'],'last':cfg['windowEnd'],
        'formatVersion':2,'edgeFormatVersion':3,'coordinateScale':scale,'coordinateOrigin':origin,'frameCounts':frame_counts,
        'uniqueCapturedVehicles':len(sampled),'discardedPositions':discarded_positions,
        'captureProbability':cfg['sampleProbability'],'interval':cfg['interval'],'times':intervals,'stride':cfg['sampleSeconds'],'frames':frames,
        **({'fcdChunks':chunks,'chunkFrameCount':60} if chunks else {'fcd':pack(binary)}),'edgeData':pack(edge_data),
        'metrics':{'scheduled':requested,'routed':router_count,'departed':completed+running,'arrived':completed,
         'unfinished':running,'neverInserted':router_count-completed-running,'routingFailures':requested-router_count,
         'teleports':teleports,'meanTripMins':round(duration/max(completed,1)/60,2),
         'meanTripMiles':round(route_length/max(completed,1)/1609.344,2),
         'meanDelayMins':round(time_loss/max(completed,1)/60,2),
         'vmt':round(distance/1609.344,1),'vht':round(sample_sum/3600,1),
         'speedMph':round(distance/max(sample_sum,1)*2.236936,2),'elapsedSeconds':None if elapsed is None else round(elapsed,1)}}
    assert frames==(cfg['windowEnd']-cfg['warmup'])//cfg['sampleSeconds']+1 and len(sampled)>0 and completed>0 and len(intervals)==(cfg['windowEnd']-cfg['warmup'])//cfg['interval'] and math.isfinite(distance)
    dest=Path(output_dir) if output_dir else (PROCESSED/'matched' if path.name.startswith('matched-') else PROCESSED)
    dest.mkdir(exist_ok=True)
    put(dest/f"{result['id']}.json",result)
    put(path/'checkpoint.json',{'sumoSummary':status,'result':result['metrics'],'settings':cfg})
    print(path.name,result['metrics'],flush=True)
