"""Check cached route endpoints and passenger-permitted turn lane connections.

Checks the lane pair on every directed edge transition. It does not model
mid-edge lane changes or infer restrictions missing from the SUMO network.
"""
import argparse,gzip,json,sqlite3
from collections import Counter
from lxml import etree
p=argparse.ArgumentParser();p.add_argument('network');p.add_argument('cache');p.add_argument('--limit',type=int,default=0);p.add_argument('--output',required=True);a=p.parse_args()
db=sqlite3.connect('file:'+a.cache+'?mode=ro',uri=True)
q='select origin,destination,route from routes where route is not null order by origin,destination'+(' limit '+str(a.limit) if a.limit else '')
paths=[]; pairs=set();ids=set();endpoint_errors=0
for origin,dest,route in db.execute(q):
 es=route.split();endpoint_errors+=((es[0],es[-1])!=(origin,dest));paths.append(es);ids.update(es);pairs.update(zip(es,es[1:]))
db.close()
lanes={};connections={}
with gzip.open(a.network,'rb') as f:
 for _,e in etree.iterparse(f,events=['end'],tag=('edge','connection'),huge_tree=True):
  if e.tag=='edge' and e.get('id') in ids:
   for lane in e.findall('lane'):
    allow=lane.get('allow');deny=lane.get('disallow','').split()
    if (not allow or 'passenger' in allow.split()) and 'passenger' not in deny and 'all' not in deny:
     lanes.setdefault(e.get('id'),set()).add(lane.get('index'))
  elif e.tag=='connection':
   key=(e.get('from'),e.get('to'))
   if key in pairs:connections.setdefault(key,[]).append((e.get('fromLane'),e.get('toLane'),e.get('via')))
  e.clear()
  while e.getprevious() is not None:del e.getparent()[0]
missing_edges=ids-lanes.keys()
via_ids={via for cs in connections.values() for _,_,via in cs if via}
permitted_vias=set()
with gzip.open(a.network,'rb') as f:
 for _,lane in etree.iterparse(f,events=['end'],huge_tree=True):
  if lane.tag=='lane' and lane.get('id') in via_ids:
   allow=lane.get('allow');deny=lane.get('disallow','').split()
   if (not allow or 'passenger' in allow.split()) and 'passenger' not in deny and 'all' not in deny:permitted_vias.add(lane.get('id'))
  lane.clear()
  while lane.getparent() is not None and lane.getprevious() is not None:del lane.getparent()[0]
bad={pair for pair in pairs if not any(x in lanes.get(pair[0],()) and y in lanes.get(pair[1],()) and (not via or via in permitted_vias) for x,y,via in connections.get(pair,()))}
result={'checkedRoutes':len(paths),'endpointMismatches':endpoint_errors,'edgesWithoutPassengerLane':len(missing_edges),'transitionsWithoutPassengerLanePair':len(bad),'affectedRoutes':sum(any(pair in bad for pair in zip(path,path[1:])) for path in paths),'sampleBadTransitions':[list(x) for x in sorted(bad)[:20]],'limitation':'Checks existence of passenger-permitted from/to and via lanes per network connection. Does not prove lane changes are feasible or establish completeness of mapped OSM restrictions.'}
open(a.output,'w').write(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
