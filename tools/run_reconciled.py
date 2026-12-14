"""Run an additive, fingerprinted morning correction against the frozen released baseline."""
import argparse
import gc
import gzip
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from run_expanded_production import restore_inputs
from run_simulations import CONFIG, PROCESSED, ROOT, WORK, load_network, nearby, simulate, network_file
from reconciled_demand import allocate
from route_cache import complete


def resumable_routes(path, rows):
    if not complete(path):
        return False
    events = ET.iterparse(path, events=('start','end'))
    _,root = next(events)
    expected = iter(sorted(rows,key=lambda row:row[0]))
    for event, vehicle in events:
        if event!='end' or vehicle.tag!='vehicle':
            continue
        row = next(expected,None)
        route = vehicle.find('route').get('edges')
        if row is None or (int(float(vehicle.get('depart'))),route.split(' ',1)[0],route.rsplit(' ',1)[-1]) != tuple(row[:3]):
            return False
        root.remove(vehicle)
    return next(expected,None) is None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cases', nargs='+', choices=('central','low','high','verified','observed-window'))
    parser.add_argument('--scratch', type=Path, help='Optional scratch filesystem for raw diagnostic XML.')
    args = parser.parse_args()
    restore_inputs()
    with network_file('expanded').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest() != '4c630d6ddb7d885b345bd4ccd4fa787760778b1c5734656e54b00996689f879e':
            raise ValueError('Frozen baseline network changed')
    cfg = CONFIG | json.loads((ROOT/'simulation/expanded-production.json').read_text())
    path = PROCESSED/'diagnostics/expanded-baseline-demand.json.gz'
    if hashlib.sha256(path.read_bytes()).hexdigest() != '55462222b69a592742373990a6b4b84d9a0260e7bc00b18175f61b3b194cfab3':
        raise ValueError('Morning baseline changed')
    with gzip.open(path,'rt') as stream:
        base = json.load(stream)['rows']
    h = json.loads((PROCESSED/'housing.json').read_text())
    audit = json.loads((ROOT/'research/reconciled-housing.json').read_text())['includes']
    zones = json.loads((PROCESSED/'commutes-expanded.json').read_text())['zones']
    earnings = json.loads((PROCESSED/'relocation-workplace-earnings.json').read_text())
    net,allowed = load_network('expanded')
    sites = []
    for p in h['projects']:
        evidence = audit.get(p['name'])
        verified = p.get('scenarioGroup')=='verified-active'
        if not (evidence or verified):
            continue
        central = p['scenarioUnits'] if verified else evidence[0]
        a = nearby(net,allowed,*p['coordinates'],count=3)
        if not a:
            raise ValueError('Missing access for '+p['name'])
        restricted = min(central,50 if p['name']=='156 CALIFORNIA AVE' else p['restricted'] or 0)
        sites.append({'id':p['id'],'coordinates':p['coordinates'],'access':a,'units':central,
                      'restricted':restricted,'verified':verified,
                      'low':central if verified else evidence[1],
                      'high':central if verified else evidence[2]})
    assert len(sites)==len(audit)+18
    del net,allowed
    gc.collect()
    output = PROCESSED/'expanded-playback'
    for case in args.cases:
        strength, mode = {'central':(.8,0), 'low':(.35,0), 'high':(1.4,.15), 'verified':(.8,0),'observed-window':(.8,0)}[case]
        selected = [site for site in sites if case!='verified' or site['verified']]
        participation=cfg['peakWindowShare']
        if case=='observed-window':
            acs=json.loads((ROOT/'research/diagnostics/reconciled-acs-benchmarks.json').read_text())
            participation=acs['departures']['Palo Alto']['generatedWindowShare']
        rows,allocation = allocate(base,selected,zones,earnings,cfg|{'peakWindowShare':participation},strength,mode)
        if case=='observed-window':
            allocation['departureBenchmarkShare']=participation
        allocation.update(scope='Reconciled pipeline' if case!='verified' else 'Conservative inventory with revised relocation',
                          coverageLow=sum(s['low'] for s in selected),coverageHigh=sum(s['high'] for s in selected))
        sid = 'am-reconciled-100' if case=='central' else f'am-relocation-{case}'
        out = output if case=='central' else WORK/'reconciled-sensitivity'
        out.mkdir(exist_ok=True)
        result = out/f'{sid}.json'
        log = WORK/f'expanded-{sid}'
        log.mkdir(exist_ok=True)
        changes = json.dumps(allocation,sort_keys=True)
        print(sid,changes,flush=True)
        (log/'allocation.json').write_text(changes+'\n')
        if result.exists():
            saved=json.loads(result.read_text())
            if saved['allocation']!=allocation:
                raise ValueError('Existing scenario has different relocation inputs')
            continue
        raw_files=('edges.xml','vehicles.xml.gz','trips-out.xml')
        if args.scratch and case!='central':
            scratch=(args.scratch/sid).resolve()
            scratch.mkdir(parents=True,exist_ok=True)
            for filename in raw_files:
                output_file=log/filename
                if output_file.is_symlink():
                    output_file.unlink()
                if output_file.exists():
                    raise ValueError(f'Move the existing raw output before using scratch: {output_file}')
                output_file.symlink_to(scratch/filename)
        reuse=resumable_routes(log/'routes.xml',rows)
        settings=cfg if case=='central' else cfg|{'sampleProbability':0.0}
        simulate('expanded-'+sid,'expanded',rows,allocation,settings,reuse,out)
        if case=='central':
            for filename in ('routes.xml','edges.xml','vehicles.xml.gz','trips-out.xml'):
                (log/filename).unlink()
        else:
            # Keep the log and summary. Export compact statistics from SUMO trip/edge files.
            from summarize_reconciled_diagnostic import summarize
            summary = summarize(log,allocation,settings)
            result.write_text(json.dumps(summary,indent=2)+'\n')
            for filename in ('routes.xml','edges.xml','vehicles.xml.gz','trips-out.xml'):
                path=log/filename
                if path.is_symlink():
                    path.resolve().unlink()
                path.unlink()


if __name__=='__main__':
    main()
