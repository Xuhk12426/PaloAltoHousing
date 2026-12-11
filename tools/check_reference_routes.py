import gzip,xml.etree.ElementTree as E
from lxml import etree
p='simulation/work/routing-benchmark/'
def read(n):
 return {v.get('id'):v.find('route').get('edges').split() for v in E.parse(p+n+'.xml').getroot().findall('vehicle')}
paths=read('dijkstra');test=E.parse(p+'sample.xml').getroot();expected={t.get('id'):(t.get('from'),t.get('to')) for t in test.findall('trip')}
need_edges={e for path in paths.values() for e in path}; need_connections={(a,b) for path in paths.values() for a,b in zip(path,path[1:])};allowed=set();links=set()
with gzip.open('simulation/work/expanded.net.xml.gz','rb') as f:
 for _,e in etree.iterparse(f,events=('end',),tag=('edge','connection'),huge_tree=True):
  if e.tag=='edge' and e.get('id') in need_edges:
   for lane in e.findall('lane'):
    allow=lane.get('allow');disallow=lane.get('disallow','').split()
    if (not allow or 'passenger' in allow.split()) and 'passenger' not in disallow:allowed.add(e.get('id'));break
  if e.tag=='connection' and (e.get('from'),e.get('to')) in need_connections:links.add((e.get('from'),e.get('to')))
  e.clear()
  while e.getprevious() is not None:del e.getparent()[0]
print('routes',len(paths),'endpoint mismatches',sum((p[0],p[-1])!=expected[k] for k,p in paths.items()),'edges without passenger access',len(need_edges-allowed),'missing directed connections',len(need_connections-links))
