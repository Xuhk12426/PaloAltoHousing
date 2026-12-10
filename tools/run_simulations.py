"""Generate paired commute demand, run SUMO, and retain offline outputs."""
import argparse
from collections import Counter
import json
import math
import random
import subprocess
import time
import xml.etree.ElementTree as ET

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from sumolib import net as sumonet
from acquire_data import ROOT
from prepare_network import WORK
from export_traffic import export_run, export_network
from route_cache import cache_routes, complete
from prepare_gateways import verified_portals

CONFIG=json.loads((ROOT/'simulation/config.json').read_text())
PROCESSED=ROOT/'data/processed'
PORTALS={
 'NW': [(-122.245,37.529,101),(-122.248,37.541,101),(-122.238,37.477,280),(-122.244,37.488,280),(-122.244,37.487,82)],
 'NE': [(-122.034,37.537,84),(-121.974,37.544,880),(-121.978,37.544,880),(-121.985,37.537,880)],
 'SE': [(-121.889,37.412,237),(-121.889,37.394,101),(-121.895,37.388,101),(-121.893,37.284,87),(-121.887,37.323,280),(-121.884,37.338,101)],
 'SW': [(-122.036,37.285,85),(-122.049,37.294,85),(-122.083,37.303,280),(-122.094,37.306,280),(-122.107,37.302,85)],
}

def load_network(name):
    net=sumonet.readNet(str(WORK/f'{name}.net.xml'),withInternal=False)
    edges=[e for e in net.getEdges() if e.allows('passenger')]
    ids={e.getID():i for i,e in enumerate(edges)}
    links=[(i,ids[b.getID()]) for i,e in enumerate(edges) for b,connections in e.getOutgoing().items()
           if b.getID() in ids and any(c.getFromLane().allows('passenger') and c.getToLane().allows('passenger') for c in connections)]
    a,b=zip(*links)
    graph=csr_matrix((np.ones(len(links)),(a,b)),shape=(len(edges),len(edges)))
    _, components=connected_components(graph,directed=True,connection='strong')
    main=np.bincount(components).argmax()
    return net,{e.getID() for e,c in zip(edges,components) if c==main}

def nearby(net, allowed, lon,lat, count=5, highway=False, direction=None):
    x,y=net.convertLonLat2XY(lon,lat)
    def choose(radius):
        candidates=[]
        for e,distance in net.getNeighboringEdges(x,y,radius):
            if e.getID() not in allowed or e.getLength()<18: continue
            freeway=('motorway' in e.getType() or 'trunk' in e.getType())
            ax,ay=e.getFromNode().getCoord()
            bx,by=e.getToNode().getCoord()
            headings={'NW':(1,-1),'NE':(-1,-1),'SE':(-1,1),'SW':(1,1)}
            if direction:
                name, entering=direction
                dx,dy=headings[name]
                if ((bx-ax)*dx+(by-ay)*dy>0)!=entering: continue
            score=distance+(0 if freeway==highway else 900)
            candidates.append((score,e.getID()))
        return sorted(candidates)
    candidates=choose(1200)
    if not candidates: candidates=choose(5500)
    return [e for _,e in candidates[:count]]

def zone_edges(net, allowed, zones, match_gateways=False):
    res={}
    for k,xy in zones.items():
        nearest=nearby(net,allowed,*xy)
        if nearest: res[k]=(nearest,nearest)
    if match_gateways:
        portals=verified_portals(net,allowed)
        print('Reference-matched gateway edges', {k:[len(a),len(b)] for k,(a,b) in portals.items()},flush=True)
        return res|portals
    for k,xy in PORTALS.items():
        src,dst=([e for x,y,r in xy for e in nearby(net,allowed,x,y,2,highway=r!=82,direction=(k,d))] for d in (True,False))
        if src and dst: res[k]=(list(dict.fromkeys(src)),list(dict.fromkeys(dst)))
    return res

def departure(rng):
    if rng.random()<.20:
        return rng.randrange(CONFIG['generateUntil'])
    return int(rng.triangular(0,CONFIG['generateUntil'],4100))

def build_baseline(net,allowed, evening=False, match_gateways=False):
    census=json.loads((PROCESSED/'commutes.json').read_text())
    zones=zone_edges(net,allowed,census['zones'],match_gateways)
    rng=random.Random(CONFIG['seed']+(100 if evening else 0))
    factor=CONFIG['weekdayAttendance']*CONFIG['autoPersonShare']*CONFIG['peakWindowShare']/CONFIG['autoOccupancy']
    out=[]
    for a,b,n in census['flows']:
        n=math.floor(n*factor+rng.random())
        if evening: a,b=b,a
        if a not in zones or b not in zones: continue
        for _ in range(n):
            origin,dest=rng.choice(zones[a][0]),rng.choice(zones[b][1])
            if origin!=dest: out.append([departure(rng),origin,dest,a,b,'work'])
    work=list(out)
    for _ in range(round(len(work)*CONFIG['nonWorkShareOfCommuteDemand'])):
        _,s,t,a,b,_=rng.choice(work)
        out.append([int(rng.uniform(0,CONFIG['generateUntil'])),s,t,a,b,'background'])
    return out,zones

def housing_changes(baseline,zones,net,allowed,fraction,evening):
    p=json.loads((PROCESSED/'housing.json').read_text())
    eligible=[r for r in p['projects'] if r.get('scenarioUnits',0)>0]
    planned=sum(r['scenarioUnits'] for r in eligible)
    rng=random.Random(CONFIG['seed']+800+int(evening))
    out=[row.copy() for row in baseline]
    reloc_pool=[i for i,(_,_,_,a,b,k) in enumerate(out) if k=='work' and
        ((a.endswith('P') and not b.endswith('P')) if evening else (b.endswith('P') and not a.endswith('P')))]
    rng.shuffle(reloc_pool)
    target_pool=[r for r in baseline if r[5]=='work' and r[3 if evening else 4].endswith('P')]
    outbound=[r for r in baseline if r[5]=='work' and r[4 if evening else 3].endswith('P') and not r[3 if evening else 4].endswith('P')]
    changes=Counter()
    allocations=[]
    for row in eligible:
        units=round(row['scenarioUnits']*fraction)
        if units<=0: continue
        x,y=row['coordinates']
        access=nearby(net,allowed,x,y)
        assert access, row['address']
        allocations.append([row['id'],units])
        occupied=units*CONFIG['homeOccupancy']
        workers=occupied*CONFIG['workersPerHome']
        worker_trips=workers*CONFIG['weekdayAttendance']*CONFIG['peakWindowShare']
        local=worker_trips*CONFIG['localJobShare']
        relocate=local*CONFIG['localRelocationShare']
        projected=round(relocate*CONFIG['autoPersonShare']/CONFIG['autoOccupancy']+rng.random()-.5)
        for _ in range(min(projected,len(reloc_pool))):
            index=reloc_pool.pop()
            direction=2 if evening else 1
            changes['redirected']+=1
            choices=[e for e in access if e!=out[index][1 if evening else 2]]
            if choices and rng.random() < CONFIG['localVehicleConversion']/(CONFIG['autoPersonShare']/CONFIG['autoOccupancy']):
                out[index][direction]=rng.choice(choices)
            else:
                out[index]=None
                changes['removed']+=1
        new_local=(local-relocate)*CONFIG['localVehicleConversion']
        new_out=(worker_trips-local)*CONFIG['outboundVehicleConversion']
        new_nonwork=occupied*CONFIG['additionalLocalCarTripsPerOccupiedUnit']
        for amount,pool,kind in [(new_local,target_pool,'newLocalWork'),(new_out,outbound,'newOutboundWork'),(new_nonwork,target_pool,'newLocalOther')]:
            for _ in range(round(amount+rng.random()-.5)):
                ref=rng.choice(pool)
                a,b=(ref[1],rng.choice(access)) if evening else (rng.choice(access),ref[2])
                if kind=='newLocalOther' and rng.random()<.5: a,b=b,a
                if a!=b:
                    out.append([departure(rng),a,b,'housing','housing',kind])
                    changes[kind]+=1
    unit_count=sum(n for _,n in allocations)
    return [r for r in out if r is not None],{'selectedCapacity':planned,'units':unit_count,
        'occupied':round(unit_count*CONFIG['homeOccupancy']),
        'residents':round(unit_count*CONFIG['homeOccupancy']*CONFIG['personsPerHome']),
        'projects':allocations,'changes':changes}

def command(args,log):
    with log.open('w') as handle:
        result=subprocess.run(args,stdout=handle,stderr=subprocess.STDOUT)
    if result.returncode: raise RuntimeError(f'{args[0]} failed. See {log.name}')

def simulate(name,network,rows,allocation,cfg,reuse_routes=False):
    path=WORK/name
    path.mkdir(exist_ok=True)
    start=time.monotonic()
    net=str(WORK/f'{network}.net.xml')
    if reuse_routes:
        if not complete(path/'routes.xml'):
            raise ValueError(f'Route cache is missing or incomplete for {name}')
    else:
        cache_routes(path,net,sorted(rows,key=lambda r:r[0]),cfg['seed'],command)
    extra=ET.Element('additional')
    ET.SubElement(extra,'edgeData',id='atlas',period=str(cfg['interval']),begin=str(cfg['warmup']),
        end=str(cfg['windowEnd']),file='edges.xml',excludeEmpty='true',withInternal='false')
    ET.ElementTree(extra).write(path/'measures.add.xml')
    model_args=['--mesosim','true','--meso-interpolate-pos','true','--meso-junction-control','true',
        '--meso-junction-control.limited','true','--meso-tls-penalty','1'] if network=='region' else []
    command(['sumo','-n',net,'-r',str(path/'routes.xml'),'-a',str(path/'measures.add.xml'),
        '--begin','0','--end',str(cfg['duration']),'--seed',str(cfg['seed']),'--no-step-log','true',
        '--time-to-teleport','600','--max-depart-delay','-1',
        '--tripinfo-output',str(path/'trips-out.xml'),'--tripinfo-output.write-unfinished','true',
        '--summary-output',str(path/'summary.xml'),'--summary-output.period','60',
        '--device.fcd.probability',str(cfg['sampleProbability']),'--device.fcd.deterministic','true',
        '--device.fcd.period',str(cfg['sampleSeconds']),'--fcd-output',str(path/'vehicles.xml.gz'),
        '--fcd-output.geo','true','--fcd-output.attributes','id,x,y','--precision.geo','6',*model_args],path/'sumo.log')
    export_run(path,allocation,cfg,len(rows),time.monotonic()-start)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('percent',nargs='*',type=int,default=[0])
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--matched-gateways',action='store_true',help='Use road-reference-matched external portals.')
    parser.add_argument('--evening',action='store_true')
    parser.add_argument('--reuse-routes',action='store_true',help='Reuse an intact route file generated for the same demand and configuration.')
    args=parser.parse_args()
    network='smoke' if args.smoke else 'region'
    net,allowed=load_network(network)
    print(network,len(net.getEdges()),'strongly connected passenger edges',len(allowed),flush=True)
    if args.smoke:
        points=[(-122.154,37.437),(-122.132,37.424),(-122.140,37.438)]
        e=[nearby(net,allowed,*xy,2) for xy in points]
        rows=[[t,e[t%3][0],e[(t+1)%3][1]] for t in range(0,480,4)]
        config=CONFIG|dict(duration=900,warmup=0,windowEnd=900,interval=300,sampleProbability=.5)
        export_network(net,network)
        simulate('smoke',network,rows,{},config)
        return
    if not (PROCESSED/'network.json').exists(): export_network(net,network)
    baseline,zones=build_baseline(net,allowed,args.evening,args.matched_gateways)
    print('Baseline scheduled',len(baseline),'zones',len(zones),flush=True)
    period='pm' if args.evening else 'am'
    for pct in args.percent:
        name=f'{period}-{pct}'
        output=PROCESSED/'matched' if args.matched_gateways else PROCESSED
        if (output/f'{name}.json').exists(): continue
        if args.matched_gateways:name='matched-'+name
        allocation={'units':0,'occupied':0,'residents':0,'projects':[],'changes':{}}
        rows=baseline
        if pct: rows,allocation=housing_changes(baseline,zones,net,allowed,pct/100,args.evening)
        simulate(name,network,rows,allocation,CONFIG,args.reuse_routes)

if __name__=='__main__':main()
