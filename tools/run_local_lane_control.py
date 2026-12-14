"""Run the seed-matched original-lane control for the localized audit.

This uses full regional context and records only the audited road links. It is
not a production scenario and does not write or replace playback assets.
Requires the ignored network, routes, and diagnostics under simulation/work.
"""
from __future__ import annotations
import json, subprocess, time
from pathlib import Path
import xml.etree.ElementTree as ET
import run_full_context_local_correction as correction

ROOT=correction.ROOT
DIAG=correction.DIAG

def main():
    correction.build_corrected_network()
    correction.build_future_routes()
    edges=correction.targeted_edges()
    seed=367
    add=DIAG/'full-context-original-lane.add.xml'
    root=ET.Element('additional')
    edgefile=(DIAG/f'future-3725-original-lane-s{seed}.edges.xml.gz').resolve()
    ET.SubElement(root,'edgeData',id='reported-local-sites',period='300',begin='1800',end='9000',
                  edges=' '.join(edges),excludeEmpty='true',withInternal='false',file=str(edgefile))
    ET.ElementTree(root).write(add,encoding='utf-8',xml_declaration=True)
    summary=(DIAG/f'future-3725-original-lane-s{seed}.summary.xml').resolve()
    log=DIAG/f'future-3725-original-lane-s{seed}.log'
    command=[str(ROOT/'.venv/bin/sumo'),'-n',str(correction.NET),'-r',str(correction.FULL_FUTURE),
      '-a',str(add.resolve()),'--begin','0','--end','9900','--seed',str(seed),'--no-step-log','true',
      '--time-to-teleport','600','--max-depart-delay','-1','--mesosim','true',
      '--meso-interpolate-pos','true','--meso-junction-control','true','--meso-junction-control.limited','true',
      '--meso-tls-penalty','0','--summary-output',str(summary),'--summary-output.period','60']
    started=time.monotonic()
    with log.open('w') as f: subprocess.run(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True)
    index=DIAG/'full-context-run-index.json'
    data=json.loads(index.read_text())
    data['results']=[r for r in data['results'] if not (r.get('scenario')=='future-3725' and r.get('seed')==seed and r.get('networkVariant')=='original-lane')]
    data['results'].append({'scenario':'future-3725','seed':seed,'networkVariant':'original-lane',
      'elapsedSeconds':round(time.monotonic()-started,1),'networkChange':'none; release network',
      'routeMethod':'same future route file as corrected-lane seed 367',
      'summary':str(summary.relative_to(ROOT)),'edgeData':str(edgefile.relative_to(ROOT)),
      'scheduledTrips':177811,'comparison':'same routes, seed and SUMO configuration as corrected-lane seed 367'})
    index.write_text(json.dumps(data,indent=2)+'\n')
    print(f'Wrote targeted original-lane control measurements for {len(edges)} links in {time.monotonic()-started:.1f}s')

if __name__=='__main__': main()
