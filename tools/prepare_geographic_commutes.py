"""Prepare measured, connected access-to-access route comparisons.

Routes follow the retained passenger SUMO network and turn connections. Their
fixed path is selected from free-flow network costs, then all published times
are calculated from the genuine edge exposure and speed outputs for that path.
No traffic simulation is performed here.
"""
import gzip
import json
import math
import struct
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

from expanded_release import DATA, ROOT, load_expanded
from prepare_resident_insights import decode, peak_record

MILE = 1609.344
MPH = 3600 / MILE
LOCATIONS = json.loads((ROOT/'research/commute-locations.json').read_text())['locations']
PREFERRED = [
    ('us101','US 101',('US‑101','US 101')),
    ('i280','I-280',('I‑280','I-280')),
    ('i880','I-880',('I‑880','I-880')),
    ('i680','I-680',('I‑680','I-680')),
    ('ca85','CA 85',('CA 85',)),
    ('sr237','SR 237',('SR‑237','SR 237')),
    ('sr84','SR 84 / Dumbarton',('SR‑84','SR 84','Dumbarton Bridge')),
    ('ca87','CA 87',('CA‑87','CA 87')),
    ('elcamino','El Camino Real',('SR‑82','El Camino Real')),
    ('central','Central Expressway',('Central Expressway',)),
    ('lawrence','Lawrence Expressway',('Lawrence Expressway',)),
    ('foothill','Foothill Expressway',('Foothill Expressway',)),
    ('santomas','San Tomas Expressway',('San Tomas Expressway',)),
]

def network_data(path):
    net=json.loads((DATA/'expanded-network.json').read_text())
    edge_ids=json.loads(gzip.decompress((DATA/'diagnostics/expanded-edge-ids.json.gz').read_bytes()))
    if len(edge_ids)!=len(net['edges']): raise ValueError('edge index does not match network')
    index={edge:i for i,edge in enumerate(edge_ids)}
    passenger=set(); passenger_lanes=set(); meta={}
    with gzip.open(path,'rb') as source:
        events=ET.iterparse(source,events=('end',))
        for _,el in events:
            if el.tag=='edge':
                eid=el.get('id'); lanes=el.findall('lane')
                allowed=False
                for lane in lanes:
                    allow=set(lane.get('allow','').split()); deny=set(lane.get('disallow','').split())
                    if ('passenger' in allow or 'all' in allow or (not allow and 'passenger' not in deny and 'all' not in deny)):
                        allowed=True;passenger_lanes.add(lane.get('id'))
                if eid in index:
                    if allowed: passenger.add(eid)
                    limit=max((float(lane.get('speed','0')) for lane in lanes),default=0)
                    meta[index[eid]]={'id':eid,'from':el.get('from'),'to':el.get('to'),'speed':limit}
                el.clear()
            elif el.tag=='connection':
                el.clear()
    # Parse connections in a separate streaming pass so edge lane permissions
    # are fully known and via lanes can be checked.
    graph=[[] for _ in edge_ids]
    with gzip.open(path,'rb') as source:
        events=ET.iterparse(source,events=('end',))
        for _,el in events:
            if el.tag=='connection':
                a,b=el.get('from'),el.get('to'); ia,ib=index.get(a),index.get(b)
                via=el.get('via')
                if (ia is not None and ib is not None and a in passenger and b in passenger
                        and f"{a}_{el.get('fromLane')}" in passenger_lanes
                        and f"{b}_{el.get('toLane')}" in passenger_lanes
                        and (not via or via in passenger_lanes)):
                    graph[ia].append(ib)
                el.clear()
    return net,edge_ids,meta,graph

def distance_and_anchor(net,edge,lon,lat):
    ox,oy=net['origin'];scale=net['scale'];coords=edge[-1]
    best=(float('inf'),None)
    for j in range(0,len(coords),2):
        x=ox+coords[j]/scale;y=oy+coords[j+1]/scale
        d=math.hypot((x-lon)*.795,y-lat)*111000
        if d<best[0]:best=(d,(round(x,6),round(y,6)))
    return best

def anchors(net,passenger_indices):
    import numpy as np
    xy=[];edge_for=[]
    ox,oy=net['origin'];scale=net['scale'];all_edges=net['edges']
    for i in passenger_indices:
        coords=all_edges[i][-1]
        for j in (0,len(coords)-2):
            xy.append(((ox+coords[j]/scale)*.795*111000,(oy+coords[j+1]/scale)*111000))
            edge_for.append((i,(round(ox+coords[j]/scale,6),round(oy+coords[j+1]/scale,6))))
    tree=cKDTree(np.asarray(xy,dtype=np.float64));found={}
    for key,city,name,lon,lat in LOCATIONS:
        distances,near=tree.query((lon*.795*111000,lat*111000),k=min(2048,len(xy)))
        unique={}
        for distance,point_index in zip(np.atleast_1d(distances),np.atleast_1d(near)):
            i,p=edge_for[int(point_index)]
            if distance<=2000 and (i not in unique or distance<unique[i][0]):unique[i]=(float(distance),p)
        items=sorted((d,i,p) for i,(d,p) in unique.items())[:12]
        if not items: raise ValueError(f'No passenger road within 2 km of {name}')
        found[key]={'id':key,'city':city,'name':name,'reference':[lon,lat],
                    'accessOptions':[{'edge':i,'offsetM':round(d,1),'point':p,
                                      'road':net['names'][net['edges'][i][0]] or 'Unnamed road'}
                                     for d,i,p in items]}
    return found

def preference_cost(name,edge,base):
    if name=='any': return base
    if edge['name'] in PREFERRED_BY_ID[name]: return base*.72
    # A modest, disclosed penalty finds a real route using the requested road
    # while allowing access roads and ramps to connect it.
    return base*1.35

PREFERRED_BY_ID={key:set(names) for key,_,names in PREFERRED}

def cost_graph(graph,net,meta,places,preference):
    import numpy as np
    n=len(graph);rows=[];cols=[];weights=[]
    for u,neighbors in enumerate(graph):
        for v in set(neighbors):
            e=meta.get(v)
            if not e:continue
            raw=net['edges'][v][3]/max(e['speed'],1)
            # SUMO stores speed in m/s. Conversion can inherit its 100 km/h
            # default on local roads. This affects route choice only, never
            # the published SUMO speed. Use an explicit 40 km/h routing cost
            # proxy where that inherited default is detected.
            if net['edges'][v][1] <= 1 and e['speed']*3.6 >= 90:
                raw=net['edges'][v][3]/(40/3.6)
            raw=preference_cost(preference,{'name':net['names'][net['edges'][v][0]]},raw)
            rows.append(u);cols.append(v);weights.append(raw)
    nloc=len(LOCATIONS)
    for src,place in enumerate(places):
        for access in place['accessOptions']:
            rows.append(n+src);cols.append(access['edge']);weights.append(access['offsetM']/11.1)
    return coo_matrix((np.asarray(weights,dtype=np.float64),(np.asarray(rows,dtype=np.int32),np.asarray(cols,dtype=np.int32))),
                      shape=(n+nloc,n+nloc)).tocsr()

def route_from_tree(tree, virtual, net, starts, ends, preference='any'):
    dist,prev=tree
    options=[(dist[x['edge']]+x['offsetM']/11.1,x) for x in ends if dist[x['edge']]<float('inf')]
    if not options:return None
    _,end_access=min(options,key=lambda x:x[0]);end=end_access['edge']
    path=[end]
    while prev[path[-1]]>=0 and prev[path[-1]]!=virtual:path.append(int(prev[path[-1]]))
    path.reverse()
    if preference!='any' and not any(net['names'][net['edges'][i][0]] in PREFERRED_BY_ID[preference] for i in path):
        return None
    start_edge=path[0]
    start_access=min((x for x in starts if x['edge']==start_edge),key=lambda x:x['offsetM'])
    return path,start_access,end_access

def route_stats(path, edges, sid, bins):
    length=sum(edges[i][3] for i in path)
    midpoint=0; cumulative=0
    for i in path:
        cumulative+=edges[i][3]
        if cumulative>=length/2: midpoint=i;break
    def minutes(blocks):
        total=0; coverage=0; covered_m=0; min_exposure=None; min_entries=None; short=0; insufficient=[]
        for edge in path:
            rec=peak_record(blocks,edge)
            exp=sum(block.get(edge,(0,0,0,0))[0] for block in blocks)
            entries=sum(block.get(edge,(0,0,0,0))[2]+block.get(edge,(0,0,0,0))[3] for block in blocks)
            if rec is None or rec<=0:
                insufficient.append(edge);continue
            total+=edges[edge][3]/rec/60;coverage+=1;covered_m+=edges[edge][3]
            min_exposure=exp if min_exposure is None else min(min_exposure,exp)
            min_entries=entries if min_entries is None else min(min_entries,entries)
            if edges[edge][3]<40:short+=1
        full=coverage==len(path)
        return {'minutes':round(total,3) if full else None,
                'coverage':coverage,'segments':len(path),'miles':round(length/MILE,2),
                'coveredMeters':covered_m,'routeMeters':length,
                'distanceCoverage':round(covered_m/length,4) if length else 0,
                'mph':round(length/MILE*60/total,2) if full and total>0 else None,
                'probeEntries':sum(b.get(midpoint,(0,0,0,0))[2] for b in blocks),
                'minObservedExposureS':min_exposure,'minObservedEntries':min_entries,
                'shortSegments':short,'missingEdges':insufficient[:8]}
    peak=minutes(bins)
    bybin=[minutes([block]) for block in bins]
    return {'peak':peak,'bins':[x['minutes'] for x in bybin],
            'binCoverage':[x['coverage'] for x in bybin],
            'binDistanceCoverage':[x['distanceCoverage'] for x in bybin]}

def route_points(path, net, edges, max_points=48):
    points=[]
    for i in path:
        coords=edges[i][-1]
        if len(coords)>=4:
            for j in (0,len(coords)-2):
                x=net['origin'][0]+coords[j]/net['scale'];y=net['origin'][1]+coords[j+1]/net['scale']
                if not points or points[-1] != [x,y]:points.append([x,y])
    if len(points)>max_points:
        step=(len(points)-1)/(max_points-1)
        points=[points[round(j*step)] for j in range(max_points)]
    return [[round(x,5),round(y,5)] for x,y in points]

def main():
    folder,net,settings,runs=load_expanded()
    _,edge_ids,meta,graph=network_data(DATA/'diagnostics/expanded.net.xml.gz')
    if len(meta)!=len(net['edges']):raise ValueError('not all release edges have passenger attributes')
    passenger_ids={m['id'] for m in meta.values()}
    places=anchors(net,[i for i,e in enumerate(edge_ids) if e in passenger_ids])
    route_rows=[];unconnected=[]
    pref_catalog=[('any','Automatic free-flow route')]+[(k,'Route using '+label) for k,label,_ in PREFERRED]
    place_list=[places[item[0]] for item in LOCATIONS]
    for pref,label in pref_catalog:
        costs=cost_graph(graph,net,meta,place_list,pref)
        distances,predecessors=dijkstra(costs,directed=True,indices=[len(graph)+i for i in range(len(LOCATIONS))],return_predecessors=True)
        for origin_index,origin in enumerate(LOCATIONS):
            a=places[origin[0]]['accessOptions']; virtual=len(graph)+origin_index
            tree=(distances[origin_index],predecessors[origin_index])
            for destination in LOCATIONS:
                if origin[0]==destination[0]:continue
                b=places[destination[0]]['accessOptions']
                found=route_from_tree(tree,virtual,net,a,b,pref)
                if not found:continue
                path,start,end=found
                if not path or path[0]!=start['edge'] or path[-1]!=end['edge']:
                    raise ValueError(f'route endpoint mismatch: {origin[0]} to {destination[0]}')
                if any(path[j+1] not in graph[path[j]] for j in range(len(path)-1)):
                    raise ValueError(f'non-contiguous passenger route: {origin[0]} to {destination[0]}')
                if pref!='any' and not any(net['names'][net['edges'][i][0]] in PREFERRED_BY_ID[pref] for i in path):continue
                actual_names=[]
                for i in path:
                    name=net['names'][net['edges'][i][0]]
                    if name and (not actual_names or actual_names[-1]!=name):actual_names.append(name)
                route_length=sum(net['edges'][i][3] for i in path)
                middle=0; distance=0
                for edge_id in path:
                    distance+=net['edges'][edge_id][3]
                    if distance>=route_length/2:middle=edge_id;break
                route_rows.append({'id':f'{origin[0]}|{destination[0]}|{pref}',
                    'fromId':origin[0],'toId':destination[0],'preference':pref,
                    'preferenceLabel':label,'road':' → '.join(actual_names[:5]) or 'Connected regional route',
                    'edges':path,'miles':round(route_length/MILE,2),'probe':middle,
                    'points':route_points(path,net,net['edges']),
                    'fromAccess':start,'toAccess':end,'scenarios':{},
                    'routingNote':'Fixed route from passenger-legal SUMO edge connections. The automatic route minimizes static free-flow cost; a preferred-road choice applies a disclosed route-selection bias. Untagged local edges converted at 90 km/h or higher use a 40 km/h routing-cost proxy only. Neither routing choice changes measured SUMO speeds.'})
        del distances,predecessors,costs
        print(f'Routed all reachable neighborhood pairs with preference {label}; {len(route_rows):,} path records',flush=True)
    # Save connectivity as an intermediate checkpoint before the expensive
    # measurement summary pass. It can be reused when only metrics change.
    checkpoint=DATA/'resident-geographic-routes-paths.json'
    checkpoint.write_text(json.dumps({'locations':list(places.values()),'preferredRoads':[{'id':k,'label':label} for k,label,_ in PREFERRED],
                                      'routes':route_rows},separators=(',',':'))+'\n')
    if not route_rows:raise ValueError('No connected routes prepared')
    # Decode one scenario at a time to keep memory bounded. Keep only compact
    # route summaries in memory and discard each expanded edge dictionary.
    for run in runs:
        bins=decode(run)
        for route in route_rows:
            route['scenarios'][run['id']]=route_stats(route['edges'],net['edges'],run['id'],bins)
        del bins
    output={'version':2,'locations':list(places.values()),
        'preferredRoads':[{'id':k,'label':label} for k,label,_ in PREFERRED],
        'routes':route_rows,
        'method':'The 32 listed neighborhood and city reference areas are not every neighborhood or street address. Each is snapped to passenger-legal roads and routed through connected SUMO edges. The automatic route minimizes static free-flow cost; preferred-road choices bias route selection toward that corridor. Untagged local edges converted at 90 km/h or higher use a 40 km/h routing-cost proxy for route selection only. Times use exposure-weighted SUMO speeds over each route segment. A route time is shown only when all constituent edges pass the existing five-entry and 20-vehicle-second exposure screen. Values are modeled access-to-access peak summaries, not door-to-door navigation ETAs. A route can be unavailable when measurement coverage is incomplete.'}
    target=DATA/'resident-geographic-routes.json'
    target.write_text(json.dumps(output,separators=(',',':'))+'\n')
    print(json.dumps({'locations':len(places),'routes':len(route_rows),'unavailableODPairs':len(unconnected),'outputBytes':target.stat().st_size,
        'unreachableAnchors':{k:min(x['offsetM'] for x in v['accessOptions']) for k,v in places.items() if min(x['offsetM'] for x in v['accessOptions'])>500}}))

if __name__=='__main__':main()
