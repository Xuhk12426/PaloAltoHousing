"""Run the eight expanded scenarios sequentially from persistent demand and routes."""
import gc
import gzip
import hashlib
import json
import shutil
import sqlite3
from archive_expanded_routes import CACHE, OUTPUT as ROUTE_ARCHIVES, read_batch

from run_simulations import (
    ROOT, WORK, PROCESSED, CONFIG, build_baseline, housing_changes,
    load_network, simulate, network_file, complete,
)


def restore_inputs():
    artifacts = PROCESSED / 'diagnostics'
    WORK.mkdir(exist_ok=True)
    network = WORK / 'expanded.net.xml.gz'
    if not network.exists():
        temporary = network.with_suffix('.tmp')
        shutil.copyfile(artifacts / network.name, temporary)
        temporary.replace(network)
    cache = CACHE
    restored_cache = not cache.exists()
    for archive, target in [
        ('expanded-edge-ids.json.gz', WORK / 'expanded-edge-ids.json'),
        ('expanded-route-cache-119616.sqlite3.gz', cache),
    ]:
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix('.tmp')
        with gzip.open(artifacts / archive, 'rb') as src, temporary.open('wb') as dest:
            shutil.copyfileobj(src, dest)
        temporary.replace(target)
    if restored_cache:
        with sqlite3.connect(cache) as db:
            for path in sorted(ROUTE_ARCHIVES.glob('*.jsonl.gz')):
                db.executemany('INSERT OR IGNORE INTO routes VALUES (?,?,?)', read_batch(path))


def main():
    restore_inputs()
    cfg = CONFIG | json.loads((ROOT / 'simulation/expanded-production.json').read_text())
    output = PROCESSED / 'expanded-playback'
    output.mkdir(exist_ok=True)
    census = PROCESSED / 'commutes-expanded.json'
    source = PROCESSED / 'diagnostics/expanded-baseline-demand.json.gz'
    with source.open('rb') as handle:
        if hashlib.file_digest(handle, 'sha256').hexdigest() != '55462222b69a592742373990a6b4b84d9a0260e7bc00b18175f61b3b194cfab3':
            raise ValueError('Unexpected morning demand checkpoint')
    with gzip.open(source, 'rt') as handle:
        morning = json.load(handle)['rows']
    if len(morning) != 177811:
        raise ValueError('Morning demand count changed')
    with network_file('expanded').open('rb') as handle:
        if hashlib.file_digest(handle, 'sha256').hexdigest() != '4c630d6ddb7d885b345bd4ccd4fa787760778b1c5734656e54b00996689f879e':
            raise ValueError('Unexpected expanded network')

    def run(sid, rows, allocation):
        result = output / f'{sid}.json'
        if result.exists():
            saved = json.loads(result.read_text())
            if (saved['captureProbability'], saved['stride'], saved['metrics']['scheduled']) != (
                cfg['sampleProbability'], cfg['sampleSeconds'], len(rows)
            ) or any(not (output / chunk['path']).is_file() for chunk in saved['fcdChunks']):
                raise ValueError(f'Incompatible checkpoint {sid}')
            print('Retained scenario', sid, flush=True)
            return
        name = f'expanded-{sid}'
        simulate(name, 'expanded', rows, allocation, cfg, sid == 'am-0' and complete(WORK / name / 'routes.xml'), output)
        for filename in ('edges.xml', 'vehicles.xml.gz', 'trips-out.xml'):
            (WORK / name / filename).unlink()
        if sid != 'am-0':
            (WORK / name / 'routes.xml').unlink()

    run('am-0', morning, {'units': 0, 'occupied': 0, 'residents': 0, 'projects': [], 'changes': {}})
    net, allowed = load_network('expanded')
    evening, zones = build_baseline(net, allowed, True, True, census, 'expanded')
    runs = []
    for sid, base, fraction, pm, expanded in [
        ('am-25', morning, .25, False, False), ('am-50', morning, .5, False, False),
        ('am-75', morning, .75, False, False), ('am-100', morning, 1, False, False),
        ('am-expanded-100', morning, 1, False, True), ('pm-0', evening, 0, True, False),
        ('pm-100', evening, 1, True, False),
    ]:
        if fraction:
            rows, allocation = housing_changes(base, zones, net, allowed, fraction, pm, expanded, census)
        else:
            rows = base
            allocation = {'units': 0, 'occupied': 0, 'residents': 0, 'projects': [], 'changes': {}}
        if len(rows) != len(base) or any(row[0] != previous[0] or row[3:] != previous[3:] for row, previous in zip(rows, base)):
            raise ValueError(f'Population or departure mismatch in {sid}')
        runs.append((sid, rows, allocation))
    del net, allowed, zones
    gc.collect()
    for sid, rows, allocation in runs:
        run(sid, rows, allocation)


if __name__ == '__main__':
    main()
