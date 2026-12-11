"""Compare clustered gateway injection with upstream-only entries on the same road.

Exploratory counterfactual, not a calibrated replacement. Preserves departure times,
trip counts and destinations. Routes are recomputed for changed origin/destination pairs.
"""
import json
from pathlib import Path
from collections import Counter
from run_simulations import CONFIG, WORK, build_baseline, command, load_network
from route_cache import cache_routes

net, allowed = load_network('region')
rows, zones = build_baseline(net, allowed, False, True)
replacement = {}
for zone in ('NW', 'NE', 'SE', 'SW'):
    sources = zones[zone][0]
    upstream = {}
    for edge_id in sources:
        edge = net.getEdge(edge_id)
        for other_id in sources:
            if other_id != edge_id and net.getEdge(other_id) in edge.getOutgoing():
                # Only collapse same-type continuous links with matching lane counts.
                other = net.getEdge(other_id)
                if edge.getType() == other.getType() and edge.getLaneNumber() == other.getLaneNumber():
                    upstream.setdefault(other_id, []).append(edge_id)
    for origin in sources:
        edge_id = origin
        seen = set()
        while edge_id in upstream and len(upstream[edge_id]) == 1 and edge_id not in seen:
            seen.add(edge_id)
            edge_id = upstream[edge_id][0]
        if edge_id != origin:
            replacement[(zone, origin)] = edge_id

changed = Counter()
revised = []
for row in rows:
    row = row.copy()
    replacement_edge = replacement.get((row[3], row[1]))
    if replacement_edge and replacement_edge != row[2]:
        changed[(row[1], replacement_edge)] += 1
        row[1] = replacement_edge
    revised.append(row)
assert len(rows) == len(revised)
assert all(a[0] == b[0] and a[2:] == b[2:] for a, b in zip(rows, revised))
path = WORK / 'audit-upstream'
path.mkdir(exist_ok=True)
report = {'scheduled': len(rows), 'tripsChanged': sum(changed.values()),
          'origins': [{'old': a, 'new': b, 'trips': n} for (a, b), n in changed.most_common()],
          'note': 'Exploratory physical insertion sensitivity. Not established as representative external demand.'}
(ROOT := Path(__file__).resolve().parents[1]).joinpath('research/diagnostics/gateway-sensitivity.json').write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps(report, indent=2), flush=True)
cache_routes(path, str(WORK/'region.net.xml'), sorted(revised, key=lambda row: row[0]), CONFIG['seed'], command)
