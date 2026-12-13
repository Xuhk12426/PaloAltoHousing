"""Reproduce the full verified morning run with trip-level output for paired analysis."""
import gc
import gzip
import json

from run_expanded_production import restore_inputs
from run_simulations import (
    CONFIG, PROCESSED, ROOT, WORK, command, complete, housing_changes,
    load_network, network_file, route_pairs,
)


def main():
    restore_inputs()
    with gzip.open(PROCESSED / 'diagnostics/expanded-baseline-demand.json.gz', 'rt') as handle:
        base = json.load(handle)['rows']
    path = WORK / 'commute-cohort-am-100'
    path.mkdir(exist_ok=True)
    if not complete(path / 'routes.xml'):
        net, allowed = load_network('expanded')
        rows, allocation = housing_changes(base, {}, net, allowed, 1, False, False,
                                            PROCESSED / 'commutes-expanded.json')
        del net, allowed
        gc.collect()
        actual = sorted(rows, key=lambda row: row[0])
        expected = sorted(base, key=lambda row: row[0])
        assert all(a[0] == b[0] and a[3:] == b[3:] for a, b in zip(actual, expected, strict=True))
        route_pairs(path, str(network_file('expanded')), actual, CONFIG['seed'])
        (path / 'changed-ids.json').write_text(json.dumps([
            i for i, (a, b) in enumerate(zip(actual, expected, strict=True)) if a[1:3] != b[1:3]
        ]))
    settings = CONFIG | json.loads((ROOT / 'simulation/expanded-production.json').read_text())
    command(['sumo', '-n', str(network_file('expanded')), '-r', str(path / 'routes.xml'),
             '--begin', '0', '--end', str(settings['duration']), '--seed', str(settings['seed']),
             '--no-step-log', 'true', '--time-to-teleport', '600', '--max-depart-delay', '-1',
             '--tripinfo-output', str(path / 'trips.xml.gz'), '--tripinfo-output.write-unfinished', 'true',
             '--mesosim', 'true', '--meso-interpolate-pos', 'true', '--meso-junction-control', 'true',
             '--meso-junction-control.limited', 'true', '--meso-tls-penalty', str(settings['mesoTlsPenalty'])],
            path / 'sumo.log')


if __name__ == '__main__':
    main()
