"""Verify baseline/future route endpoints and keep reusable compact pairing keys."""
import gzip
import json
from collections import Counter
from prepare_resident_insights import children
from expanded_release import ROOT, DATA, read

WORK=ROOT/'simulation/work'


def routes(stream):
    for vehicle in children(stream):
        if vehicle.tag=='vehicle':
            edges=vehicle.find('route').get('edges')
            yield int(vehicle.get('id')),int(float(vehicle.get('depart'))),edges


def main():
    folder=WORK/'expanded-am-reconciled-100'
    before=WORK/'expanded-am-0/routes.xml'
    opener=open if before.is_file() else gzip.open
    if not before.is_file():
        before=before.with_suffix('.xml.gz')
    with gzip.open(DATA/'diagnostics/expanded-baseline-demand.json.gz','rt') as stream:
        rows=sorted(json.load(stream)['rows'],key=lambda r:r[0])
    moved=[]
    by_origin=Counter()
    origins=[]
    with opener(before,'rb') as a, (folder/'routes.xml').open('rb') as b:
        for i,(left,right,row) in enumerate(zip(routes(a),routes(b),rows,strict=True)):
            lid,lt,lr=left
            rid,rt,rr=right
            assert lid==rid==i and lt==rt==row[0] and lr.rsplit(' ',1)[-1]==rr.rsplit(' ',1)[-1]
            old=lr.split(' ',1)[0]
            new=rr.split(' ',1)[0]
            if old==new:
                assert lr==rr
            else:
                moved.append([i,row[5],row[4].endswith('P'),1800<=lt<9000])
            by_origin[new]+=1
            origins.append(new)
    changes=read(folder/'allocation.json')['changes']
    assert sum(m[1]=='work' for m in moved)==changes['existingWorkersRelocated']
    assert sum(m[1]=='background' for m in moved)==changes['existingNonworkTripsRelocated']
    (folder/'paired-route-audit.json').write_text(json.dumps({'moved':moved,'originCounts':by_origin,
                                                            'verifiedRoutePairs':len(rows)},separators=(',',':')))
    with gzip.open(folder/'route-origins.json.gz','wt') as stream:
        json.dump(origins,stream,separators=(',',':'))
    print(len(rows),'paired routes,',len(moved),'only home endpoints changed')


if __name__=='__main__':
    main()
