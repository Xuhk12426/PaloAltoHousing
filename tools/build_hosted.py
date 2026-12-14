"""Build the hosted multi-file edition with lazy scenario and time-chunk loading."""
import argparse,base64,csv,gzip,json,os,re,shutil,struct,subprocess
from pathlib import Path
from expanded_release import load_expanded, expanded_corridors
ROOT=Path(__file__).resolve().parents[1];DATA=ROOT/'data/processed/matched';OUT=ROOT/'dist/site';WEB=ROOT/'web'
def read(path):return json.loads(path.read_text())
def impact_reliability(road_count=None):
    """Pair audited local reruns with production edge indices for display-only flags."""
    audit_path=ROOT/'research/diagnostics/reported-road-change-audit.json'
    rerun_path=ROOT/'research/diagnostics/local-traffic-reruns.json'
    if not audit_path.exists() or not rerun_path.exists():return None
    audit=read(audit_path);reruns=read(rerun_path)
    by_edge={row['edgeId']:row for row in reruns['edgeComparisons']}
    flags={}
    for row in audit['cases'].values():
        diag=by_edge.get(row['sumoEdgeId'])
        if not diag or row['edgeIndex']<0 or (road_count is not None and row['edgeIndex']>=road_count):continue
        seeds=diag.get('fullContextCorrectedLane',{})
        left=seeds.get('367',{}).get('futureMinusBaselineMph')
        right=seeds.get('368',{}).get('futureMinusBaselineMph')
        if left is None or right is None:continue
        spread=abs(left-right);mean_magnitude=(abs(left)+abs(right))/2
        # A spread larger than the mean absolute effect indicates the sign or
        # magnitude is not reproduced consistently by these two tested seeds.
        seed_sensitive=max(abs(left),abs(right))>=1 and spread>mean_magnitude
        baseline_exposure=[seeds[s]['baseline']['exposureVehicleSeconds'] for s in ('367','368')
                           if s in seeds and 'baseline' in seeds[s]]
        short_low_exposure=(row['lengthM']<=10 and baseline_exposure and max(baseline_exposure)<500)
        default_muted=seed_sensitive or bool(short_low_exposure)
        reasons=[]
        if seed_sensitive:reasons.append('The matched speed-change estimates are seed-sensitive')
        if short_low_exposure:reasons.append('The audited 6 m link has baseline exposure below 500 vehicle-seconds in both seeds')
        flags[str(row['edgeIndex'])]={
            'edgeId':row['sumoEdgeId'],'road':row['name'],'lengthM':row['lengthM'],
            'seed367Mph':round(left,2),'seed368Mph':round(right,2),
            'seedSensitive':seed_sensitive,'shortLowExposure':bool(short_low_exposure),
            'baselineExposure367':seeds.get('367',{}).get('baseline',{}).get('exposureVehicleSeconds'),
            'baselineExposure368':seeds.get('368',{}).get('baseline',{}).get('exposureVehicleSeconds'),
            'defaultMuted':default_muted,
            'defaultReason':'; '.join(reasons) if reasons else None}
    # A focused full-context follow-up for the 234 m San Mateo link. This is
    # separate from the earlier nearby-road campaign and uses the same
    # symmetric seed-sensitivity rule as the other audited links.
    focused_path=ROOT/'research/diagnostics/single-edge-860806079.json'
    focused=read(focused_path) if focused_path.exists() else None
    if focused:
        i=focused['edgeIndex']; pair=focused['matchedSeeds']
        if i>=0 and (road_count is None or i<road_count):
            left=pair['367']['futureMinusBaselineMph'];right=pair['368']['futureMinusBaselineMph']
            spread=abs(left-right);mean_magnitude=(abs(left)+abs(right))/2
            sensitive=max(abs(left),abs(right))>=1 and spread>mean_magnitude
            flags[str(i)]={
                'edgeId':focused['edgeId'],'road':focused['name'],'lengthM':focused['lengthM'],
                'seed367Mph':round(left,2),'seed368Mph':round(right,2),
                'seedSensitive':sensitive,'shortLowExposure':False,
                'baselineExposure367':pair['367']['baselineExposureVehicleSeconds'],
                'baselineExposure368':pair['368']['baselineExposureVehicleSeconds'],
                'defaultMuted':sensitive,
                'defaultReason':'The speed-change direction reverses across the two matched diagnostic seeds; queue onset is not reproducible at this link.' if sensitive else None,
                'diagnosticOnly':True,
            }
    return {'scenario':'am-reconciled-100','seedIds':[367,368],
            'source':'Targeted full-context SUMO diagnostics; diagnostic only, not production scenario outputs.',
            'method':'The nearby diagnostic set measured 67 links; paired seed comparisons were retained for 22 specifically audited links. A separate full-context paired follow-up tested the 234 m unnamed southeastbound San Mateo link. A link is seed-sensitive when at least one tested speed delta exceeds the map\'s existing 1 mph sensitivity setting and the absolute difference between seed-specific deltas exceeds their mean absolute delta. The specifically audited 6 m East Trimble fragment is also muted because its baseline exposure is below 500 vehicle-seconds in both seeds. Untested edges are not marked reliable or unreliable by this evidence.',
            'edges':flags}

def resident_data(road_count=None):
    processed=ROOT/'data/processed'
    evidence=ROOT/'research/reconciled-housing.json'
    paired=ROOT/'research/diagnostics/reconciled-paired-trips.json'
    correction={'housingReconciliation':read(evidence)}
    audit=ROOT/'research/diagnostics/reconciled-caltrans-audit.json'
    if audit.exists():
        correction['caltransAudit']=read(audit)
    if paired.exists():
        correction['reconciledPairs']=read(paired)
    route_file=processed/'resident-geographic-routes.json'
    if route_file.exists():
        route_raw=route_file.read_bytes()
        route_asset='geographic-routes-'+__import__('hashlib').sha256(route_raw).hexdigest()[:12]+'.json.gz'
        (OUT/'assets').mkdir(parents=True,exist_ok=True)
        (OUT/'assets'/route_asset).write_bytes(gzip.compress(route_raw,compresslevel=6,mtime=0))
        correction['geographicRoutesAsset']='./assets/'+route_asset
        route_index=read(route_file)
        correction['geographicLocationCount']=len(route_index['locations'])
    reliability=impact_reliability(road_count)
    if reliability:correction['impactReliability']=reliability
    return {**correction, **{key:read(processed/name) for key,name in (
        ('resident','resident-insights.json'),('cohorts','resident-cohorts.json'),
        ('relocationSensitivity','relocation-sensitivity.json')) if (processed/name).exists()}}
def housing_data():
    h=read(ROOT/'data/processed/housing.json')
    with (ROOT/'research/housing_eligibility_audit.tsv').open() as f:
        h['eligibilityAudit']=[{k:r[k] for k in ('id','name','address','status','gross','existingResidentialReplaced','verifiedNetAdditions','estimatedNetLow','estimatedNetHigh','scenarioGroup','decision','reason','confidence','supportingSources')} for r in csv.DictReader(f,delimiter='\t')]
    return h
def packed_network(n):
    data=bytearray()
    for name,cls,speed,length,coords in n.pop('edges'):
        data.extend(struct.pack('<HBBHH',name,cls,speed,length,len(coords)));data.extend(struct.pack(f'<{len(coords)}H',*coords))
    n['packedEdges']=base64.b64encode(data).decode('ascii');return n
def frames(raw,version,count):
    off=0;out=[]
    for _ in range(count):
        start=off;n=struct.unpack_from('<I' if version==2 else '<H',raw,off)[0];off+=4 if version==2 else 2
        width=8 if version==2 else 6;off+=n*width
        if off>len(raw):raise ValueError('truncated SUMO frame data')
        out.append(raw[start:off])
    if off!=len(raw):raise ValueError('unparsed SUMO frame bytes')
    return out
def main():
    if OUT.exists():shutil.rmtree(OUT)
    OUT.mkdir(parents=True);(OUT/'assets/scenarios').mkdir(parents=True)
    release=read(ROOT/'simulation/release.json');c=read(ROOT/'data/processed/commutes.json')
    try:version=subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=ROOT,text=True).strip()
    except Exception:version='local'
    parser=argparse.ArgumentParser()
    parser.add_argument('--expanded',action='store_true')
    args=parser.parse_args()
    use_expanded=args.expanded or release.get('scenarioDirectory')=='expanded-playback'
    network=read(ROOT/'data/processed/network.json')
    corridors=read(ROOT/'research/corridors.json')
    config=read(ROOT/'simulation/config.json')
    play=ROOT/'data/processed/playback'
    if use_expanded:
        play,network,settings,runs=load_expanded()
        config.update(settings)
        corridors=expanded_corridors()
        c=read(ROOT/'data/processed/commutes-expanded.json')
    elif (play/'manifest.json').exists():runs=[read(play/f"{s['id']}.json") for s in read(play/'manifest.json')['scenarios']]
    else:runs=[read(p) for p in sorted((ROOT/'data/processed'/release['scenarioDirectory']).glob('*.json')) if re.fullmatch(r'(am|pm)-(?:expanded-)?\d+\.json',p.name)]
    ids={s['id'] for s in runs}
    if not {'pm-0','pm-100'}.issubset(ids):runs=[s for s in runs if not s['id'].startswith('pm-')]
    manifest=[]
    for s in runs:
        s.setdefault('captureProbability',.025);s.setdefault('formatVersion',1);s.setdefault('edgeFormatVersion',1)
        sid=s['id'];dest=OUT/'assets/scenarios'/sid;dest.mkdir();chunks=[]
        if s.get('fcdChunks'):
            for ch in s['fcdChunks']:
                name=Path(ch.get('path',ch.get('url',''))).name
                try:os.link(play/ch['path'],dest/name)
                except OSError:shutil.copy2(play/ch['path'],dest/name)
                chunks.append({'url':f'./assets/scenarios/{sid}/{name}?v={version}','first':ch['first'],'count':ch['count']})
            chunk_size=s.get('chunkFrameCount',60);payload=dict(s)
        else:
            raw=gzip.decompress(base64.b64decode(s['fcd']));fr=frames(raw,s['formatVersion'],s['frames']);chunk_size=60
            for first in range(0,len(fr),chunk_size):
                name=f'{first//chunk_size:04}.bin.gz';blob=b''.join(fr[first:first+chunk_size]);(dest/name).write_bytes(gzip.compress(blob,compresslevel=6,mtime=0));chunks.append({'url':f'./assets/scenarios/{sid}/{name}?v={version}','first':first,'count':len(fr[first:first+chunk_size])})
            payload={k:v for k,v in s.items() if k!='fcd'}
        payload['fcdChunks']=chunks;payload['chunkFrameCount']=chunk_size
        (OUT/'assets/scenarios'/f'{sid}.json.gz').write_bytes(gzip.compress(json.dumps(payload,separators=(',',':')).encode(),compresslevel=6,mtime=0))
        manifest.append({k:v for k,v in s.items() if k not in ('fcd','edgeData','fcdChunks','frameCounts','uniqueCapturedVehicles','discardedPositions')}|{'asset':f'./assets/scenarios/{sid}.json.gz?v={version}','edgeData':None})
    # Compact summaries retain edge measures only in each lazy scenario asset.
    road_count=len(network['edges'])
    network_bytes=json.dumps(packed_network(network),separators=(',',':')).encode()
    (OUT/'assets/network.json.gz').write_bytes(gzip.compress(network_bytes,compresslevel=6,mtime=0))
    core={'networkAsset':f'./assets/network.json.gz?v={version}','roadCount':road_count,'housing':housing_data(),
      'context':read(ROOT/'data/processed/context.json'),'commuting':{'groups':c['groups'],'zoneCount':len(c['zones']),'homeCounties':c['homeCounties']},
      'config':config,'sources':read(ROOT/'research/sources.json'),'scenarios':manifest,
      'visualShare':1,'householdDemand':read(ROOT/'research/household-demand.json'),'corridors':corridors,'expandedRegionalModel':use_expanded,**resident_data(road_count)}
    page=(WEB/'index.html').read_text().replace('<style>/* STYLES */</style>','<link rel="stylesheet" href="./styles.css">')
    page=page.replace('/* PAYLOAD */',json.dumps(core,separators=(',',':')).replace('<','\\u003c'))
    page=page.replace('<script>/* MAP */</script>','<script defer src="./map.js"></script>')
    page=page.replace('<script>/* APP */</script>','<script defer src="./app.js"></script><script defer src="./method.js"></script>')
    page=page.replace('<script>/* RESIDENT */</script>','<script defer src="./resident.js"></script>')
    for asset in ('styles.css','map.js','app.js','method.js','resident.js'):
        page=page.replace(f'./{asset}',f'./{asset}?v={version}')
    (OUT/'index.html').write_text(page)
    for f in ('styles.css','map.js','app.js','method.js','resident.js'):shutil.copy2(WEB/f,OUT/f)
    total=sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file())
    print(json.dumps({'scenarios':len(runs),'files':sum(p.is_file() for p in OUT.rglob('*')),'deploymentBytes':total,'deploymentMiB':round(total/1048576,2),'trajectoryChunkFiles':sum(len(s['fcdChunks']) for s in runs)}))
if __name__=='__main__':main()
