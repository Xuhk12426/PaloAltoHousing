"""Derive compact, reproducible public comparisons from the eight production runs."""
import base64
from collections import defaultdict
import gzip
import heapq
import json
import math
import struct
import xml.etree.ElementTree as ET

from expanded_release import DATA, ROOT, load_expanded, expanded_corridors

M_PER_MILE = 1609.344
# Place labels describe access points near each anchor. Paths use connected, named road edges.
ROUTES = [
    ('us101', 'US 101', 'US‑101', ('Redwood City', -122.208, 37.487), ('Palo Alto', -122.114, 37.440)),
    ('us101-south', 'US 101', 'US‑101', ('Palo Alto', -122.114, 37.440), ('Sunnyvale', -122.014, 37.405)),
    ('i280', 'I-280', 'I‑280', ('Page Mill Road', -122.147, 37.377), ('Foothill Boulevard', -122.070, 37.340)),
    ('sr237', 'SR 237', 'SR‑237', ('Sunnyvale', -122.009, 37.406), ('North San Jose', -121.960, 37.425)),
    ('dumbarton', 'SR 84 / Dumbarton Bridge', 'SR‑84', ('Peninsula approach', -122.141, 37.504), ('East Bay approach', -122.087, 37.516)),
    ('ca85', 'CA 85', 'CA 85', ('Sunnyvale', -122.065, 37.365), ('Cupertino', -122.055, 37.331)),
    ('i880', 'I-880', 'I‑880', ('South Fremont', -121.928, 37.468), ('Milpitas', -121.922, 37.427)),
    ('elcamino', 'El Camino Real', 'SR‑82', ('Palo Alto · Page Mill', -122.139, 37.418), ('Mountain View · Showers', -122.104, 37.401)),
    ('middlefield', 'Middlefield Road', 'Middlefield Road', ('Palo Alto · Oregon', -122.129, 37.439), ('Palo Alto · San Antonio', -122.104, 37.421)),
]


def children(stream):
    events = ET.iterparse(stream, events=('start', 'end'))
    _, root = next(events)
    depth = 0
    for event, element in events:
        if event == 'start':
            depth += 1
        else:
            if depth == 1:
                yield element
                root.remove(element)
            depth -= 1


def decode(run):
    binary = gzip.decompress(base64.b64decode(run['edgeData']))
    offset = 0
    result = []
    row = struct.Struct('<IIHII')
    for _ in run['times']:
        count, = struct.unpack_from('<I', binary, offset)
        offset += 4
        end = offset + row.size * count
        result.append({edge: (seconds, speed / 36, entered, starts)
                       for edge, seconds, speed, entered, starts in row.iter_unpack(memoryview(binary)[offset:end])})
        offset = end
    if offset != len(binary):
        raise ValueError('Unexpected edge payload length')
    return result


def peak_record(bins, edge):
    records = [block.get(edge, (0, 0, 0, 0)) for block in bins]
    exposure = sum(record[0] for record in records)
    if exposure < 20 * sum(record[0] > 0 for record in records) or sum(r[2] + r[3] for r in records) < 5:
        return None
    return sum(r[0] * r[1] for r in records) / exposure if exposure else None


def build_routes(network, ids, source):
    names, edges = network['names'], network['edges']
    by_name = defaultdict(set)
    allowed_names = {spec[2] for spec in ROUTES}
    for index, edge in enumerate(edges):
        name = names[edge[0]]
        if name in allowed_names and edge[3] > 0:
            by_name[name].add(index)
    selected = {edge_id:i for i,edge_id in enumerate(ids)}
    graph = defaultdict(set)
    permitted = set()
    with gzip.open(source, 'rb') as stream:
        for element in children(stream):
            if element.tag == 'edge':
                edge_id=element.get('id')
                for lane in element.findall('lane'):
                    allow=lane.get('allow')
                    deny=lane.get('disallow','').split()
                    if (not allow or 'passenger' in allow.split() or 'all' in allow.split()) and 'passenger' not in deny and 'all' not in deny:
                        permitted.add(lane.get('id'))
            elif element.tag == 'connection':
                origin,destination=element.get('from'),element.get('to')
                a,b=selected.get(origin),selected.get(destination)
                via=element.get('via')
                if a is not None and b is not None and (
                    f"{origin}_{element.get('fromLane')}" in permitted
                    and f"{destination}_{element.get('toLane')}" in permitted
                    and (not via or via in permitted)
                ):
                    graph[a].add(b)


    def coords(i):
        xy = edges[i][-1]
        x, y = network['origin']
        return [(x + a / network['scale'], y + b / network['scale']) for a, b in zip(xy[::2], xy[1::2])]

    def near(point, group, heading):
        x, y = point[1:]
        options = []
        for i in group:
            points = coords(i)
            direction = (points[-1][0]-points[0][0])*heading[0] + (points[-1][1]-points[0][1])*heading[1]
            if direction <= 0:
                continue
            distance = min(math.hypot((a-x)*.795,b-y) * 111000 for a,b in points)
            options.append((distance, i))
        return sorted(p for p in options if p[0] < 950)[:12]

    def shortest(start, end, group):
        heading = (end[1]-start[1],end[2]-start[2])
        targets = {i: d for d, i in near(end, group, heading)}
        starts = near(start, group, heading)
        queue = []
        costs = {}
        for d, i in starts:
            costs[i] = 4*d
            heapq.heappush(queue, (costs[i], i, [i]))
        best = (float('inf'), [])
        while queue:
            cost, edge, path = heapq.heappop(queue)
            if cost >= best[0]:
                break
            if cost != costs[edge]:
                continue
            if edge in targets and len(path) > 1 and cost+4*targets[edge] < best[0]:
                best = cost+4*targets[edge], path
            for neighbor in sorted(graph[edge]):
                next_cost = cost + edges[neighbor][3] * (1 if neighbor in group else 5)
                if next_cost < costs.get(neighbor,float('inf')):
                    costs[neighbor] = next_cost
                    heapq.heappush(queue,(next_cost,neighbor,path+[neighbor]))
        return best[1]

    routes = []
    for slug, label, name, a, b in ROUTES:
        for direction, (start,end) in enumerate(((a,b),(b,a))):
            path = shortest(start, end, by_name[name])
            if not path:
                print('No connected path:', label, start[0], 'to', end[0])
                continue
            points = [point for i in path for point in coords(i)]
            length = sum(edges[i][3] for i in path)
            routes.append({'id':f'{slug}-{direction}','road':label,'from':start[0],'to':end[0],
                           'edges':path,'miles':round(length/M_PER_MILE,2),'points':points})
    return routes


def route_estimate(edges, bins, path):
    def minutes(measured):
        if any(not measured[i] for i in path):
            return None
        return sum(edges[i][3]/measured[i] for i in path)/60
    speeds = {i:peak_record(bins,i) for i in path}
    peak = minutes(speeds)
    periods = [minutes({i:peak_record([block], i) for i in path}) for block in bins]
    # One fixed middle edge in each direction avoids counting travelers on every link traversed.
    length = sum(edges[i][3] for i in path)
    mileage = 0
    for edge in path:
        mileage += edges[edge][3]
        if mileage >= length/2:
            break
    representative = [block.get(edge,(0,0,0,0)) for block in bins]
    return {'minutes':round(peak,2) if peak is not None else None,
            'bins':[round(value,2) if value is not None else None for value in periods],
            'mph':round(length/M_PER_MILE*60/peak,2) if peak else None,
            'count':sum(r[2] for r in representative),'counts':[r[2] for r in representative],
            'probe':edge,'slowBins':sum(peak_record([block],edge) is not None and r[1] < edges[edge][2]/3.6*.6
                                          for block,r in zip(bins,representative)),
            'observedBins':sum(peak_record([block],edge) is not None for block in bins)}


def area_estimates(network,bins_by_id):
    # Common local-road sample. Compare with the same baseline exposure weights in each paired run.
    areas = [('Palo Alto',-122.14,37.433),('East Palo Alto',-122.129,37.467),
             ('Menlo Park',-122.181,37.454),('Mountain View',-122.084,37.395),
             ('Sunnyvale',-122.035,37.373),('Santa Clara',-121.972,37.355),
             ('Milpitas',-121.903,37.43),('San Jose',-121.895,37.338)]
    result = {}
    for sid, bins in bins_by_id.items():
        base = bins_by_id[sid[:3]+'0']
        rows = []
        for name,x,y in areas:
            bids = []
            for i,(label,cls,speed,length,xy) in enumerate(network['edges']):
                if cls > 3 or length < 30:
                    continue
                middle = (len(xy)//4)*2
                lon = network['origin'][0]+xy[middle]/network['scale']
                lat = network['origin'][1]+xy[middle+1]/network['scale']
                if math.hypot((lon-x)*.795,lat-y)*111 < 2:
                    bids.append(i)
            measured = [(i,peak_record(base,i),peak_record(bins,i)) for i in bids]
            covered = [(i,a,b) for i,a,b in measured if a is not None and b is not None]
            weights = [sum(block.get(i,(0,))[0] for block in base) for i,_,_ in covered]
            total = sum(weights)
            if covered and total:
                rows.append({'name':name,'near':[x,y],'edges':len(covered),'baselineEdges':sum(a is not None for _,a,_ in measured),
                             'before':round(2.236936*sum(a*w for (_,a,_),w in zip(covered,weights))/total,2),
                             'after':round(2.236936*sum(b*w for (_,_,b),w in zip(covered,weights))/total,2)})
        result[sid]=rows
    return result


def main():
    _,network,_,runs = load_expanded()
    ids = json.loads(gzip.decompress((DATA/'diagnostics/expanded-edge-ids.json.gz').read_bytes()))
    if len(ids) != len(network['edges']):
        raise ValueError('Network edge index mismatch')
    routes = build_routes(network,ids,DATA/'diagnostics/expanded.net.xml.gz')
    if len(routes) < 10:
        raise ValueError('Too few connected route examples')
    areas = {}
    screenlines = [dict(corridor=c['label'], direction=direction, edge=edge, near=c['near'], values={})
                   for c in expanded_corridors() for direction,edge in zip(c['directions'],c['edges'])]
    for route in routes:
        if route['id'].startswith(('elcamino-', 'middlefield-')):
            path=route['edges']
            half=sum(network['edges'][edge][3] for edge in path)/2
            for edge in path:
                half-=network['edges'][edge][3]
                if half<=0:
                    break
            a,b=network['edges'][edge][-1][-2:]
            x,y=network['origin']
            screenlines.append(dict(corridor=route['road'],direction='Toward '+route['to'],edge=edge,
                                    near=[x+a/network['scale'],y+b/network['scale']],values={}))
    for route in routes:
        route['scenarios'] = {}
    for run in runs:
        sid = run['id']
        periods = decode(run)
        if sid.endswith('-0'):
            baseline = periods
        for route in routes:
            route['scenarios'][sid] = route_estimate(network['edges'],periods,route['edges'])
        for probe in screenlines:
            probe['values'][sid] = route_estimate(network['edges'],periods,[probe['edge']])
        areas.update(area_estimates(network,{sid[:3]+'0':baseline,sid:periods}))
    for route in routes:
        route['points'] = [[round(x,5),round(y,5)] for x,y in route['points']]
    output = {'routes':routes,'areas':areas,'screenlines':screenlines,
              'runs':[{'id':run['id'],'metrics':run['metrics'],'allocation':run['allocation']} for run in runs]}
    (DATA/'resident-insights.json').write_text(json.dumps(output,separators=(',',':'))+'\n')
    for route in routes:
        sample = [route['scenarios'][sid]['minutes'] for sid in ('am-0','am-100','pm-0','pm-100')]
        print(route['road'],route['from'],'→',route['to'],route['miles'],sample)


if __name__ == '__main__':
    main()
