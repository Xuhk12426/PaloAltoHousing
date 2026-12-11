"""Reuse identical static routes across scenarios and route newly created pairs once."""
import xml.etree.ElementTree as ET

def parse_routes(path):
    pairs={}
    with path.open('rb') as handle:
        events=ET.iterparse(handle,events=('start','end'))
        _,root=next(events)
        for event,e in events:
            if event!='end' or e.tag!='vehicle':continue
            r=e.find('route')
            if r is not None:
                route=r.get('edges')
                a,_,tail=route.partition(' ')
                b=tail.rsplit(' ',1)[-1] or a
                pairs.setdefault((a,b),route)
            root.remove(e)
    return pairs

def complete(path):
    if not path.exists():return False
    with path.open('rb') as f:
        f.seek(max(path.stat().st_size-20,0))
        return f.read().strip().endswith(b'</routes>')

def cache_routes(path, net, sorted_rows, seed, run, compatible_sources=None):
    pairs={}
    sources=compatible_sources or ('am-0','am-100','pm-0','matched-am-0','matched-am-100','matched-pm-0')
    for name in sources:
        source=path.parent/name/'routes.xml'
        if source!=path/'routes.xml' and complete(source):
            pairs.update(parse_routes(source))
    keys={(r[1],r[2]) for r in sorted_rows}
    missing=sorted(keys-pairs.keys())
    if missing:
        trips=ET.Element('routes')
        ET.SubElement(trips,'vType',id='car',vClass='passenger')
        for n,(a,b) in enumerate(missing):
            ET.SubElement(trips,'trip',id=str(n),depart='0',type='car',**{'from':a,'to':b})
        ET.ElementTree(trips).write(path/'new-pairs.trips.xml')
        run(['duarouter','-n',net,'-r',str(path/'new-pairs.trips.xml'),'-o',str(path/'new-pairs.xml'),
            '--ignore-errors','true','--routing-algorithm','astar','--seed',str(seed),
            '--bulk-routing','true','--routing-threads','2'],path/'router.log')
        pairs.update(parse_routes(path/'new-pairs.xml'))
    print(path.name,'unique route pairs',len(keys),'computed',len(missing),flush=True)
    with (path/'routes.xml').open('w') as out:
        out.write('<routes>\n<vType id="car" vClass="passenger" speedFactor="normc(1,0.10,0.75,1.25)"/>\n')
        for i,(t,a,b,*_) in enumerate(sorted_rows):
            route=pairs.get((a,b))
            if not route:continue
            # Edge identifiers are from our SUMO network conversion.
            out.write(f'<vehicle id="{i}" type="car" depart="{t}" departLane="best" departSpeed="max" departPos="random_free" arrivalPos="max"><route edges="{route}"/></vehicle>\n')
        out.write('</routes>\n')
