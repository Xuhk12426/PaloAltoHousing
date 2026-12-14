"""Run matched, full-context SUMO checks for one reported road edge."""
from __future__ import annotations
import gzip
import hashlib
import json
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'simulation/work'
OUT=WORK/'local-diagnostics/single-edge-860806079'
NETWORK=WORK/'expanded.net.xml.gz'
BASE=WORK/'expanded-am-0/routes.xml.gz'
FUTURE=Path('/dev/shm/paloalto-expanded-am-reconciled-100.rou.xml.gz')
EDGE='860806079'
SEEDS=(367,368)


def sha(path:Path)->str:
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def inspect(path:Path):
    intervals=[];begin=end=None
    with gzip.open(path,'rb') as f:
        for event,el in ET.iterparse(f,events=('start','end')):
            if event=='start' and el.tag=='interval':begin,end=el.get('begin'),el.get('end')
            elif event=='end' and el.tag=='edge':
                row={k:el.get(k) for k in ('id','sampledSeconds','speed','entered','departed','traveltime','occupancy','density')}
                row['begin'],row['end']=begin,end
                intervals.append(row)
                el.clear()
    exposures=[float(x['sampledSeconds'] or 0) for x in intervals]
    weighted=sum(float(x['sampledSeconds'] or 0)*float(x['speed'] or 0) for x in intervals)
    speed_mph=weighted/sum(exposures)*2.2369362921 if sum(exposures) else None
    return {'intervals':intervals,'exposureVehicleSeconds':sum(exposures),
            'entries':sum(int(x['entered'] or 0) for x in intervals),
            'departed':sum(int(x['departed'] or 0) for x in intervals),
            'meanSpeedMph':speed_mph}


def main():
    if not NETWORK.is_file() or not BASE.is_file() or not FUTURE.is_file():
        raise SystemExit('Required retained SUMO network or routes are missing; prepare inputs first.')
    OUT.mkdir(parents=True,exist_ok=True)
    add=OUT/'edge.add.xml'
    ET.ElementTree(ET.Element('additional')).write(add,encoding='utf-8',xml_declaration=True)
    root=ET.parse(add).getroot()
    ET.SubElement(root,'edgeData',id='single-edge-impact',period='300',begin='1800',end='9000',
                  edges=EDGE,excludeEmpty='true',withInternal='false',file='/dev/null')
    results=[]
    manifest={'edgeId':EDGE,'seedIds':list(SEEDS),'network':str(NETWORK.relative_to(ROOT)),
              'networkSha256':sha(NETWORK),'baselineRoutes':str(BASE.relative_to(ROOT)),
              'baselineRoutesSha256':sha(BASE),'futureRoutes':str(FUTURE),
              'futureRoutesSha256':sha(FUTURE),'measurement':'SUMO edgeData; 5-minute bins, 06:30–08:30, full regional network',
              'fcdCapture':0,'runs':results}
    checkpoint=OUT/'run-index.json'
    if checkpoint.exists():
        prior=json.loads(checkpoint.read_text())
        for key in ('edgeId','networkSha256','baselineRoutesSha256','futureRoutesSha256'):
            if prior.get(key)!=manifest.get(key):
                raise SystemExit(f'Existing diagnostic checkpoint is incompatible ({key}); refusing to reuse it.')
        results.extend(prior.get('runs',[]))
        for result in results:
            detail=inspect(ROOT/result['edgeData'])
            result.update(detail)
    for seed in SEEDS:
        for name,routes in (('baseline',BASE),('future',FUTURE)):
            runid=f'{name}-seed-{seed}'
            if any(r['id']==runid for r in results):
                continue
            edgefile=OUT/f'{runid}.edges.xml.gz';summary=OUT/f'{runid}.summary.xml';log=OUT/f'{runid}.log'
            if edgefile.is_file() and summary.is_file():
                detail=inspect(edgefile)
                result={'id':runid,'scenario':name,'seed':seed,'elapsedSeconds':None,
                        'edgeData':str(edgefile.relative_to(ROOT)),'summary':str(summary.relative_to(ROOT)),**detail}
                results.append(result)
                checkpoint.write_text(json.dumps(manifest,indent=2)+'\n')
                continue
            root.find('edgeData').set('file',str(edgefile.resolve()))
            ET.ElementTree(root).write(add,encoding='utf-8',xml_declaration=True)
            cmd=[str(ROOT/'.venv/bin/sumo'),'-n',str(NETWORK),'-r',str(routes),'-a',str(add),
                 '--begin','0','--end','9900','--seed',str(seed),'--no-step-log','true',
                 '--time-to-teleport','600','--max-depart-delay','-1','--mesosim','true',
                 '--meso-interpolate-pos','true','--meso-junction-control','true',
                 '--meso-junction-control.limited','true','--meso-tls-penalty','0',
                 '--summary-output',str(summary.resolve()),'--summary-output.period','60']
            started=time.monotonic()
            with log.open('w') as handle:
                process=subprocess.run(cmd,cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT)
            if process.returncode:
                manifest['failedRun']=runid
                checkpoint.write_text(json.dumps(manifest,indent=2)+'\n')
                raise RuntimeError(f'SUMO failed for {runid}; see {log}')
            detail=inspect(edgefile)
            result={'id':runid,'scenario':name,'seed':seed,'elapsedSeconds':round(time.monotonic()-started,1),
                    'edgeData':str(edgefile.relative_to(ROOT)),'summary':str(summary.relative_to(ROOT)),**detail}
            results.append(result)
            checkpoint.write_text(json.dumps(manifest,indent=2)+'\n')
            print(json.dumps({'completed':runid,'elapsedSeconds':result['elapsedSeconds'],
                              'speedMph':round(detail['meanSpeedMph'],2) if detail['meanSpeedMph'] is not None else None,
                              'entries':detail['entries'],'exposure':detail['exposureVehicleSeconds']}),flush=True)
    by={(r['scenario'],r['seed']):r for r in results}
    pairs=[]
    for seed in SEEDS:
        a,b=by[('baseline',seed)],by[('future',seed)]
        pairs.append({'seed':seed,'baselineMph':a['meanSpeedMph'],'futureMph':b['meanSpeedMph'],
                      'deltaMph':b['meanSpeedMph']-a['meanSpeedMph'],
                      'baselineEntries':a['entries'],'futureEntries':b['entries'],
                      'baselineExposure':a['exposureVehicleSeconds'],'futureExposure':b['exposureVehicleSeconds']})
    manifest['matchedComparisons']=pairs
    checkpoint.write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'matchedComparisons':pairs},indent=2),flush=True)


if __name__=='__main__':main()
