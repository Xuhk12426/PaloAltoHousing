"""Build one file for file:// use from reviewed and simulated inputs."""
import argparse
import base64
import csv
import gzip
import json
from pathlib import Path
import re
import struct
from expanded_release import load_expanded, expanded_corridors
from build_hosted import resident_data

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'
DATA=ROOT/'data/processed'

def read(path):return json.loads(path.read_text())

def housing_data():
    housing=read(DATA/'housing.json')
    with (ROOT/'research/housing_eligibility_audit.tsv').open() as f:
        housing['eligibilityAudit']=[{k:r[k] for k in ('id','name','address','status','gross','existingResidentialReplaced','verifiedNetAdditions','estimatedNetLow','estimatedNetHigh','scenarioGroup','decision','reason','confidence','supportingSources')} for r in csv.DictReader(f,delimiter='\t')]
    return housing

def pack_network(network):
    data=bytearray()
    for name,cls,speed,length,coords in network.pop('edges'):
        data.extend(struct.pack('<HBBHH',name,cls,speed,length,len(coords)))
        data.extend(struct.pack(f'<{len(coords)}H',*coords))
    network['packedEdges']=base64.b64encode(data).decode('ascii')
    return network

def thin_playback(run,share=.025):
    """Keep a deterministic offline display subset; retain full-simulation metrics."""
    version=run.get('formatVersion',1)
    raw=gzip.decompress(base64.b64decode(run['fcd']));out=bytearray();offset=0
    for _ in range(run['frames']):
        count=struct.unpack_from('<I' if version==2 else '<H',raw,offset)[0];offset+=4 if version==2 else 2
        width=8 if version==2 else 6;retained=[]
        for i in range(count):
            row=struct.unpack_from('<IHH' if version==2 else '<HHH',raw,offset);offset+=width
            if row[0]%40==0:retained.append(row)
        out.extend(struct.pack('<I',len(retained)))
        for row in retained:out.extend(struct.pack('<IHH',*row))
    if offset!=len(raw):raise ValueError('FCD payload contains trailing or malformed bytes')
    run['fcd']=base64.b64encode(gzip.compress(out,compresslevel=6,mtime=0)).decode('ascii')
    run['formatVersion']=2;run['trajectoryShare']=share
    run['offlineTrajectoryNote']='Offline export deterministically retains 1 in 40 of the recorded trajectories at 5-second samples; all statistics are calculated from complete SUMO outputs.'

def from_playback(run):
    if not run.get('fcdChunks'):return run
    folder=DATA/'playback';raw=b''.join(gzip.decompress((folder/ch['path']).read_bytes()) for ch in run['fcdChunks'])
    run['fcd']=base64.b64encode(gzip.compress(raw,compresslevel=6,mtime=0)).decode('ascii')
    run.pop('fcdChunks',None);run.pop('chunkFrameCount',None)
    return run

def thin_expanded(run, folder):
    """Stream chunks and keep one of every ten recorded vehicle IDs."""
    frames = bytearray()
    for chunk in run['fcdChunks']:
        with gzip.open(folder / chunk['path'], 'rb') as handle:
            for _ in range(chunk['count']):
                size = struct.unpack('<I', handle.read(4))[0]
                rows = handle.read(size * 8)
                retained = [row for row in struct.iter_unpack('<IHH', rows) if row[0] % 10 == 0]
                frames.extend(struct.pack('<I', len(retained)))
                for row in retained:
                    frames.extend(struct.pack('<IHH', *row))
            if handle.read(1):
                raise ValueError('Unexpected data after trajectory chunk')
    result = {key: value for key, value in run.items() if key not in
              ('fcdChunks', 'chunkFrameCount', 'frameCounts', 'uniqueCapturedVehicles')}
    result['fcd'] = base64.b64encode(gzip.compress(frames, compresslevel=6, mtime=0)).decode('ascii')
    result['trajectoryShare'] = .1
    result['offlineTrajectoryNote'] = 'The offline edition retains one in ten recorded trajectories with five-second samples. All road and trip statistics use complete SUMO outputs.'
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--matched-gateways',action='store_true')
    parser.add_argument('--expanded',action='store_true')
    args=parser.parse_args()
    release=read(ROOT/'simulation/release.json')
    playback=DATA/'playback'
    scenario_dir=playback if playback.joinpath('manifest.json').exists() else DATA/('matched' if args.matched_gateways else release['scenarioDirectory'])
    c=read(DATA/'commutes.json')
    use_expanded=args.expanded or release.get('scenarioDirectory')=='expanded-playback'
    if not use_expanded:
        scenarios=[from_playback(read(path)) for path in sorted(scenario_dir.glob('*.json')) if re.fullmatch(r'(am|pm)-(?:expanded-)?\d+\.json',path.name)]
        ids={run['id'] for run in scenarios}
        if not {'pm-0','pm-100'}.issubset(ids):
            scenarios=[run for run in scenarios if not run['id'].startswith('pm-')]
        for run in scenarios:
            if run.get('captureProbability') is None:
                run['captureProbability']=.025;run['trajectoryShare']=1;run['offlineTrajectoryNote']='Legacy SUMO output recorded 2.5% of vehicles every 15 seconds; all traffic statistics use full outputs.'
            elif run['captureProbability']>.025:
                thin_playback(run)
            else:
                run['trajectoryShare']=1
    network=read(DATA/'network.json')
    corridors=read(ROOT/'research/corridors.json')
    config=read(ROOT/'simulation/config.json')
    if use_expanded:
        folder,network,settings,runs=load_expanded()
        scenarios=[thin_expanded(run,folder) for run in runs]
        config.update(settings)
        corridors=expanded_corridors()
        c=read(DATA/'commutes-expanded.json')
    payload={
        'roadCount':len(network['edges']),**resident_data(len(network['edges'])),
        'network':pack_network(network),'housing':housing_data(),
        'context':read(DATA/'context.json'),'commuting':{'groups':c['groups'],'zoneCount':len(c['zones']),'homeCounties':c['homeCounties']},
        'config':config,'sources':read(ROOT/'research/sources.json'),
        'scenarios':scenarios,'householdDemand':read(ROOT/'research/household-demand.json'),'corridors':corridors,'expandedRegionalModel':use_expanded,
    }
    route_file=ROOT/'data/processed/resident-geographic-routes.json'
    if route_file.exists():
        payload['geographicRoutesGzip']=base64.b64encode(gzip.compress(route_file.read_bytes(),compresslevel=6,mtime=0)).decode('ascii')
    page=(WEB/'index.html').read_text()
    for label,file in [('STYLES','styles.css'),('MAP','map.js'),('APP','app.js'),('RESIDENT','resident.js')]:
        asset=(WEB/file).read_text()
        if label=='APP':asset+='\n'+(WEB/'method.js').read_text()
        page=page.replace(f'/* {label} */',asset)
    page=page.replace('/* PAYLOAD */',json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
    output=ROOT/'dist/PaloAltoHousing.html'
    output.parent.mkdir(exist_ok=True)
    output.write_text(page,encoding='utf-8')
    print(output,output.stat().st_size,'bytes',len(scenarios),'SUMO scenarios')

if __name__=='__main__':main()
