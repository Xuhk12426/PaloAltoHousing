"""Load the expanded release inputs and enforce the complete scenario set."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/processed'
SCENARIOS = ('am-0', 'am-25', 'am-50', 'am-75', 'am-100', 'am-expanded-100', 'pm-0', 'pm-100')


def read(path):
    return json.loads(path.read_text())


def load_expanded():
    folder = DATA / 'expanded-playback'
    network = read(DATA / 'expanded-network.json')
    settings = read(ROOT / 'simulation/expanded-production.json')
    runs = []
    optional = ('am-reconciled-100',) if (folder/'am-reconciled-100.json').is_file() else ()
    for sid in (*SCENARIOS[:-2],*optional,*SCENARIOS[-2:]):
        run = read(folder / f'{sid}.json')
        if (run['id'], run['coordinateOrigin'], run['coordinateScale'], run['edgeFormatVersion']) != (
            sid, network['origin'], network['scale'], 3
        ):
            raise ValueError(f'Incompatible network or encoding for {sid}')
        if (run['captureProbability'], run['stride']) != (settings['sampleProbability'], settings['sampleSeconds']):
            raise ValueError(f'Inconsistent trajectory recording for {sid}')
        if run['formatVersion'] != 2 or (run['first'],run['last'],run['interval']) != (1800,9000,900):
            raise ValueError(f'Unexpected recording window or vehicle format for {sid}')
        if run['discardedPositions']:
            raise ValueError(f'Coordinates outside the network encoding for {sid}')
        offset = 0
        for chunk in run['fcdChunks']:
            if chunk['first'] != offset or chunk['count'] < 1 or not (folder / chunk['path']).is_file():
                raise ValueError(f'Missing or misaligned trajectory chunk for {sid}')
            offset += chunk['count']
        if offset != run['frames']:
            raise ValueError(f'Trajectory frame count mismatch for {sid}')
        metrics = run['metrics']
        if (metrics['routed'] + metrics['routingFailures'] != metrics['scheduled']
                or metrics['departed'] + metrics['neverInserted'] != metrics['routed']
                or metrics['arrived'] + metrics['unfinished'] != metrics['departed']):
            raise ValueError(f'Trip accounting mismatch for {sid}')
        runs.append(run)
    for run in runs:
        allocation = run['allocation']
        if allocation['units'] and (allocation['scheduledTripsBefore'] != run['metrics']['scheduled']
                                    or allocation['scheduledTripsAfter'] != run['metrics']['scheduled']):
            raise ValueError(f'Housing relocation changed scheduled regional trips for {run["id"]}')
        base = next(r for r in runs if r['id'] == run['id'][:3] + '0')
        if run['metrics']['scheduled'] != base['metrics']['scheduled'] or run['times'] != base['times']:
            raise ValueError(f'Inconsistent population or measurement window for {run["id"]}')
    return folder, network, settings, runs


def expanded_corridors():
    return read(ROOT / 'research/diagnostics/expanded-screenlines.json')
