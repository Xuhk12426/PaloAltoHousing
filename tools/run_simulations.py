"""Generate paired commute demand, run SUMO, and retain offline outputs."""
import argparse
import gc
import gzip
import hashlib
from collections import Counter
from pathlib import Path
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
from export_traffic import export_run, export_network,run_fingerprint,coordinate_system
from route_cache import cache_routes, complete
from resumable_routes import route_pairs
from prepare_gateways import verified_portals

CONFIG=json.loads((ROOT/'simulation/config.json').read_text())
PROCESSED=ROOT/'data/processed'
PORTALS={
 'NW': [(-122.245,37.529,101),(-122.248,37.541,101),(-122.238,37.477,280),(-122.244,37.488,280),(-122.244,37.487,82)],
 'NE': [(-122.034,37.537,84),(-121.974,37.544,880),(-121.978,37.544,880),(-121.985,37.537,880)],
 'SE': [(-121.889,37.412,237),(-121.889,37.394,101),(-121.895,37.388,101),(-121.893,37.284,87),(-121.887,37.323,280),(-121.884,37.338,101)],
 'SW': [(-122.036,37.285,85),(-122.049,37.294,85),(-122.083,37.303,280),(-122.094,37.306,280),(-122.107,37.302,85)],
}

def network_file(name):
    compressed=WORK/f'{name}.net.xml.gz'
    return compressed if compressed.exists() else WORK/f'{name}.net.xml'
PORTALS_EXPANDED={
 'NW':[(-122.265,37.625,101),(-122.342,37.600,280),(-122.366,37.520,84)],
 'NE':[(-122.038,37.632,880),(-121.958,37.566,680),(-121.886,37.604,84)],
 'SE':[(-121.866,37.177,101),(-121.861,37.181,87),(-121.864,37.176,85)],
 'SW':[(-122.370,37.236,280),(-122.002,37.173,85),(-121.905,37.178,17)]
}

def load_network(name):
    net=sumonet.readNet(str(network_file(name)),withInternal=False)
    edges=[e for e in net.getEdges() if e.allows('passenger')]
    ids={e.getID():i for i,e in enumerate(edges)}
    links=[(i,ids[b.getID()]) for i,e in enumerate(edges) for b,connections in e.getOutgoing().items()
           if b.getID() in ids and any(c.getFromLane().allows('passenger') and c.getToLane().allows('passenger') for c in connections)]
    a,b=zip(*links)
    graph=csr_matrix((np.ones(len(links)),(a,b)),shape=(len(edges),len(edges)))
    _, components=connected_components(graph,directed=True,connection='strong')
    main=np.bincount(components).argmax()
    return net,{e.getID() for e,c in zip(edges,components) if c==main}

def nearby(net, allowed, lon,lat, count=5, highway=False, direction=None,max_radius=5500):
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
    if not candidates: candidates=choose(max_radius)
    return [e for _,e in candidates[:count]]

def zone_edges(net, allowed, zones, match_gateways=False,network_name='region'):
    res={}
    extended_snaps=[]
    for k,xy in zones.items():
        nearest=nearby(net,allowed,*xy,max_radius=15000)
        if nearest:
            res[k]=(nearest,nearest)
            x,y=net.convertLonLat2XY(*xy)
            if not any(e.getID() in allowed and e.getLength()>18
                       for e,_ in net.getNeighboringEdges(x,y,5500)):
                extended_snaps.append(k)
    if match_gateways:
        anchor_path=(ROOT/'simulation/gateways-expanded.json') if network_name=='expanded' else None
        source_osm=WORK/f'{network_name}.osm'
        portals=verified_portals(net,allowed,anchor_path,source_osm)
        print('Reference-matched gateway edges', {k:[len(a),len(b)] for k,(a,b) in portals.items()},flush=True)
        return res|portals
    portals=PORTALS_EXPANDED if network_name=='expanded' else PORTALS
    for k,xy in portals.items():
        src,dst=([e for x,y,r in xy for e in nearby(net,allowed,x,y,2,highway=r!=82,direction=(k,d))] for d in (True,False))
        if src and dst: res[k]=(list(dict.fromkeys(src)),list(dict.fromkeys(dst)))
    if extended_snaps:
        print('Census zones snapped beyond 5.5 km to retained roads (tract centroid may be over water/rural):',extended_snaps,flush=True)
    return res

def departure(rng):
    if rng.random()<.20:
        return rng.randrange(CONFIG['generateUntil'])
    return int(rng.triangular(0,CONFIG['generateUntil'],4100))

def build_baseline(net,allowed, evening=False, match_gateways=False,census_path=None,network_name='region'):
    census=json.loads((census_path or (PROCESSED/'commutes.json')).read_text())
    zones=zone_edges(net,allowed,census['zones'],match_gateways,network_name)
    rng=random.Random(CONFIG['seed']+(100 if evening else 0))
    factor=CONFIG['weekdayAttendance']*CONFIG['autoPersonShare']*CONFIG['peakWindowShare']/CONFIG['autoOccupancy']
    out=[]
    for home,job,n in census['flows']:
        n=math.floor(n*factor+rng.random())
        if home not in zones or job not in zones: continue
        for _ in range(n):
            h,w=rng.choice(zones[home][0]),rng.choice(zones[job][1])
            origin,dest=(w,h) if evening else (h,w)
            if origin!=dest:
                cohort=len(out)
                out.append([departure(rng),origin,dest,home,job,'work',cohort])
    work=list(out)
    # The existing non-work/background factor is retained for comparability,
    # but each sampled trip now keeps its source worker cohort for paired
    # household relocation. It is not an additional regional population.
    for _ in range(round(len(work)*CONFIG['nonWorkShareOfCommuteDemand'])):
        source=rng.choice(work)
        _,s,t,home,job,_,cohort=source
        out.append([int(rng.uniform(0,CONFIG['generateUntil'])),s,t,home,job,'background',cohort])
    return out,zones


def housing_changes(baseline,zones,net,allowed,fraction,evening,expanded=False,census_path=None):
    p=json.loads((PROCESSED/'housing.json').read_text())
    eligible=[r for r in p['projects'] if r.get('scenarioUnits',0)>0 and
        (r.get('scenarioGroup')=='verified-active' or (expanded and r.get('scenarioGroup')=='expanded-gross-as-net-estimate'))]
    planned=sum(r['scenarioUnits'] for r in eligible)
    out=[row.copy() for row in baseline]
    census=json.loads((census_path or (PROCESSED/'commutes.json')).read_text())
    external={'NW','NE','SE','SW'}
    local_resident_flows=[(home,job,n) for home,job,n in census['flows']
        if home not in external and not home.endswith('P')]
    region_workers=sum(n for _,_,n in local_resident_flows)
    palo_alto_workers=sum(n for _,job,n in local_resident_flows if job.endswith('P'))
    local_job_share=palo_alto_workers/max(region_workers,1)
    occupied_units=round(planned*fraction*CONFIG['homeOccupancy'])
    worker_vehicle_rate=(CONFIG['workersPerHome']*CONFIG['weekdayAttendance']*
        CONFIG['peakWindowShare']*CONFIG['autoPersonShare']/CONFIG['autoOccupancy'])
    target_workers=round(occupied_units*worker_vehicle_rate)
    rng=random.Random(CONFIG['seed']+800+int(evening))

    # Select a prefix of a deterministic project allocation. Each housing unit
    # is counted once. Work-trip destinations and departure times are retained.
    project_units=[]
    for project in eligible:
        units=round(project['scenarioUnits']*fraction)
        if units>0: project_units.append((project,units))
    unit_total=sum(n for _,n in project_units)
    target_workers=round(unit_total*CONFIG['homeOccupancy']*worker_vehicle_rate)
    site_slots=[]
    previous=0
    for project,units in project_units:
        cumulative=round((previous+units)*CONFIG['homeOccupancy']*worker_vehicle_rate)
        count=cumulative-len(site_slots)
        previous+=units
        access=nearby(net,allowed,*project['coordinates'])
        if count>0:
            assert access, project['address']
            site_slots.extend((project['id'],access) for _ in range(count))
    target_workers=min(target_workers,len(site_slots))
    site_slots=site_slots[:target_workers]

    # The work OD table supplies a regional, LODES-derived workplace mix. First
    # relocate the observed share of existing residents who already work in Palo
    # Alto (shorter inbound commute); assign remaining mover workers from other
    # regional home zones while preserving their original workplace. No trips
    # are appended, deleted, or duplicated. Outside-gateway origins are not
    # treated as known regional households.
    inbound=[]; other=[]
    for i,row in enumerate(out):
        if row[5]!='work' or row[3] in external or row[3].endswith('P'):
            continue
        (inbound if row[4].endswith('P') else other).append((i,row))
    rng.shuffle(inbound); rng.shuffle(other)
    target_inbound=min(len(inbound),round(target_workers*local_job_share))
    selected=inbound[:target_inbound]
    selected.extend(other[:max(0,target_workers-len(selected))])
    selected=selected[:len(site_slots)]
    moved_project={}
    changes=Counter()
    for (index,row),(project_id,access) in zip(selected,site_slots):
        if not access: continue
        out[index][2 if evening else 1]=access[0]
        moved_project[row[6]]=project_id
        changes['existingWorkersRelocated']+=1
        if row[4].endswith('P'):
            changes['existingPaloAltoInboundWorkersRelocated']+=1
        else:
            changes['otherRegionalWorkersRelocated']+=1
    project_rows={row['id']:row for row,_ in project_units}
    access_cache={pid:nearby(net,allowed,*project_rows[pid]['coordinates']) for pid in set(moved_project.values())}
    for row in out:
        if row[5]!='background' or row[6] not in moved_project:
            continue
        access=access_cache[moved_project[row[6]]]
        if len(access)<2: continue
        # Keep this cohort's existing non-work trip and departure time, now
        # originating and ending locally near its new home.
        row[1],row[2]=(access[-1],access[0]) if evening else (access[0],access[-1])
        changes['existingNonworkTripsRelocated']+=1

    verified_capacity=sum(r['scenarioUnits'] for r in eligible if r.get('scenarioGroup')=='verified-active')
    estimated_capacity=sum(r['scenarioUnits'] for r in eligible if r.get('scenarioGroup')=='expanded-gross-as-net-estimate')
    return out,{'scope':'expanded active pipeline: documented net plus bounded estimates only in the expanded high case' if expanded else 'verified active net additions',
        'populationAssumption':'Fixed regional population; existing worker cohorts are relocated to project origins, with original workplace and work departure retained. No work or background trip is added or removed.',
        'selectedCapacity':planned,'verifiedCapacity':verified_capacity,'estimatedCapacityHighCase':estimated_capacity,
        'verifiedUnits':sum(units for project,units in project_units if project.get('scenarioGroup')=='verified-active'),
        'estimatedUnits':sum(units for project,units in project_units if project.get('scenarioGroup')=='expanded-gross-as-net-estimate'),
        'units':unit_total,'occupied':round(unit_total*CONFIG['homeOccupancy']),
        'residents':round(unit_total*CONFIG['homeOccupancy']*CONFIG['personsPerHome']),
        'estimatedWorkers':round(unit_total*CONFIG['homeOccupancy']*CONFIG['workersPerHome']),
        'estimatedRelocatedPeakWorkerVehicles':target_workers,'lodesPaloAltoWorkplaceShare':round(local_job_share,4),
        'projects':[[project['id'],units] for project,units in project_units],
        'changes':dict(changes),'scheduledTripsBefore':len(baseline),'scheduledTripsAfter':len(out),
        'scheduleAccounting':'Same number of scheduled work and background trips as baseline; changed home-side origins only. Non-work clones remain one-for-one and are moved to the new household site.',
        'limits':'LODES measures protected jobs, not individual household identity. The relocation cohort is a synthetic aggregate matched to observed OD proportions; vehicle arrivals, teleports, queue failures, and travel times remain SUMO outputs.'}

def command(args,log):
    with log.open('w') as handle:
        result=subprocess.run(args,stdout=handle,stderr=subprocess.STDOUT)
    if result.returncode: raise RuntimeError(f'{args[0]} failed. See {log.name}')

def simulate(name,network,rows,allocation,cfg,reuse_routes=False,output_dir=None,compatible_route_sources=None):
    path=WORK/name
    path.mkdir(exist_ok=True)
    start=time.monotonic()
    net=str(network_file(network))
    if reuse_routes:
        if not complete(path/'routes.xml'):
            raise ValueError(f'Route cache is missing or incomplete for {name}')
    else:
        if network=='expanded':
            route_pairs(path,net,sorted(rows,key=lambda r:r[0]),cfg['seed'])
            (path/'router.log').write_text('Dijkstra batch logs stored with route cache.\n')
        else:
            cache_routes(path,net,sorted(rows,key=lambda r:r[0]),cfg['seed'],command,
                compatible_sources=compatible_route_sources)
    extra=ET.Element('additional')
    ET.SubElement(extra,'edgeData',id='atlas',period=str(cfg['interval']),begin=str(cfg['warmup']),
        end=str(cfg['windowEnd']),file='edges.xml',excludeEmpty='true',withInternal='false')
    ET.ElementTree(extra).write(path/'measures.add.xml')
    model_args=['--mesosim','true','--meso-interpolate-pos','true','--meso-junction-control','true',
        '--meso-junction-control.limited','true','--meso-tls-penalty',str(cfg.get('mesoTlsPenalty',1))] if network in {'region','expanded'} else []
    command(['sumo','-n',net,'-r',str(path/'routes.xml'),'-a',str(path/'measures.add.xml'),
        '--begin','0','--end',str(cfg['duration']),'--seed',str(cfg['seed']),'--no-step-log','true',
        '--time-to-teleport','600','--max-depart-delay','-1',
        '--tripinfo-output',str(path/'trips-out.xml'),'--tripinfo-output.write-unfinished','true',
        '--summary-output',str(path/'summary.xml'),'--summary-output.period','60',
        '--device.fcd.probability',str(cfg['sampleProbability']),'--device.fcd.deterministic','true',
        '--device.fcd.begin',str(cfg['warmup']),'--device.fcd.period',str(cfg['sampleSeconds']),'--fcd-output',str(path/'vehicles.xml.gz'),
        '--fcd-output.geo','true','--fcd-output.attributes','id,x,y','--precision.geo','6',*model_args],path/'sumo.log')
    if cfg['sampleProbability']>0:
        export_run(path,allocation,cfg,len(rows),time.monotonic()-start,output_dir,network_name=network)
    else:
        print(path.name,'diagnostic complete; FCD export disabled',flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('percent',nargs='*',type=int,default=[0])
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--matched-gateways',action='store_true',help='Use road-reference-matched external portals.')
    parser.add_argument('--evening',action='store_true')
    parser.add_argument('--reuse-routes',action='store_true',help='Reuse an intact route file generated for the same demand and configuration.')
    parser.add_argument('--refresh-trajectories',action='store_true',help='Rerun matching cached scenarios to record higher-density FCD and replace their processed results.')
    parser.add_argument('--expanded',action='store_true',help='Include two active City dashboard projects whose gross housing is treated as net only for a documented high case.')
    parser.add_argument('--network',choices=['region','expanded'],default='region',help='Use stable or expanded candidate SUMO network.')
    parser.add_argument('--diagnostic',action='store_true',help='Use the diagnostic no-trajectory configuration; results are not production playback data.')
    parser.add_argument('--resume-prepared',action='store_true',help='Resume a previously saved expanded baseline demand without rebuilding zone assignments.')
    args=parser.parse_args()
    network='smoke' if args.smoke else args.network
    prepared_path=WORK/'expanded-baseline-demand.json.gz'
    def prepared_fingerprint():
        files=[network_file('expanded'),PROCESSED/'commutes-expanded.json',ROOT/'simulation/gateways-expanded.json',ROOT/'tools/prepare_gateways.py',ROOT/'tools/run_simulations.py']
        h=hashlib.sha256(json.dumps(CONFIG,sort_keys=True).encode())
        for p in files:
            with p.open('rb') as f:
                while chunk:=f.read(1024*1024):h.update(chunk)
        return h.hexdigest()
    if args.resume_prepared:
        if network!='expanded' or args.percent!=[0] or args.evening or args.expanded:parser.error('--resume-prepared requires expanded-network morning baseline only')
        with gzip.open(prepared_path,'rt') as f:saved=json.load(f)
        if saved['fingerprint']!=prepared_fingerprint():raise RuntimeError('Prepared demand inputs changed; regenerate demand before resuming')
        rows=saved['rows'];print('Resuming saved baseline demand:',len(rows),'scheduled',flush=True)
        cfg=CONFIG|({'sampleProbability':0.0,'sampleSeconds':15} if args.diagnostic else {})
        simulate('expanded-am-0','expanded',rows,{'units':0,'occupied':0,'residents':0,'projects':[],'changes':{}},cfg,args.reuse_routes,PROCESSED/'regional-candidate')
        return
    net,allowed=load_network(network)
    print(network,len(net.getEdges()),'strongly connected passenger edges',len(allowed),flush=True)
    if args.smoke:
        points=[(-122.154,37.437),(-122.132,37.424),(-122.140,37.438)]
        e=[nearby(net,allowed,*xy,2) for xy in points]
        rows=[[t,e[t%3][0],e[(t+1)%3][1]] for t in range(0,480,4)]
        config=CONFIG|dict(duration=930,warmup=0,windowEnd=900,interval=300,sampleProbability=1.0,sampleSeconds=5)
        export_network(net,network)
        simulate('smoke',network,rows,{},config)
        return
    network_json=PROCESSED/('network.json' if network=='region' else f'{network}-network.json')
    if not network_json.exists(): export_network(net,network)
    census_path=PROCESSED/('commutes.json' if network=='region' else 'commutes-expanded.json')
    # The expanded region uses its road-reference-matched, one-way corridors
    # by default. The legacy nearest-point gateway set remains available only
    # to reproduce the stable network's published runs.
    use_matched_gateways=args.matched_gateways or network=='expanded'
    baseline,zones=build_baseline(net,allowed,args.evening,use_matched_gateways,census_path,network)
    print('Baseline scheduled',len(baseline),'zones',len(zones),flush=True)
    if network=='expanded' and not args.evening:
        with gzip.open(str(prepared_path)+'.tmp','wt',compresslevel=6) as f:json.dump({'fingerprint':prepared_fingerprint(),'rows':baseline},f,separators=(',',':'))
        Path(str(prepared_path)+'.tmp').replace(prepared_path)
        print('Saved fingerprinted baseline demand:',prepared_path,flush=True)
    period='pm' if args.evening else 'am'
    output=PROCESSED/('regional-candidate' if network=='expanded' else 'high-fidelity' if args.refresh_trajectories or args.expanded else 'matched' if args.matched_gateways else '.')
    output.mkdir(exist_ok=True)
    prepared=[]
    for pct in args.percent:
        name=f'{period}-'+('expanded-' if args.expanded else '')+f'{pct}'
        allocation={'units':0,'occupied':0,'residents':0,'projects':[],'changes':{}}
        rows=baseline
        if pct: rows,allocation=housing_changes(baseline,zones,net,allowed,pct/100,args.evening,args.expanded,census_path)
        prepared.append((pct,name,allocation,rows))
    # Route generation and SUMO each load their own network representation.
    # Drop the Python graph and edge references first to keep the expanded
    # 167k-edge candidate below the cloud memory limit.
    del net, allowed, zones, baseline
    gc.collect()
    for pct,name,allocation,rows in prepared:
        result_path=output/f'{name}.json'
        work_name=(('matched-' if args.matched_gateways else '')+name) if network=='region' else ('expanded-'+name)
        route_path=WORK/work_name/'routes.xml'
        if result_path.exists() and not args.refresh_trajectories and complete(route_path):
            existing=json.loads(result_path.read_text())
            origin,scale=coordinate_system(network)
            expected=run_fingerprint(CONFIG,allocation,len(rows),network_file(network),route_path,origin,scale)
            if existing.get('sourceFingerprint')==expected:
                print(name,'cached result matches network, routes, demand, configuration and capture settings',flush=True);continue
        simcfg=CONFIG|({'sampleProbability':0.0,'sampleSeconds':15} if args.diagnostic else {})
        sources=([f'expanded-am-0',f'expanded-am-100',f'expanded-pm-0'] if network=='expanded' else None)
        simulate(work_name,network,rows,allocation,simcfg,args.reuse_routes,output,compatible_route_sources=sources)

if __name__=='__main__':main()
