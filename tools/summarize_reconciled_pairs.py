"""Measure valid arrival pairs for the audited, same-ID corrected morning scenario."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys

from expanded_release import ROOT, DATA
from prepare_resident_insights import children
from summarize_commute_cohort import teleported


def trip_records(path, selected):
    opener=gzip.open if path.suffix=='.gz' else open
    records={}
    with opener(path,'rb') as stream:
        for item in children(stream):
            idx=int(item.get('id'))
            if idx in selected:
                records[idx]=(float(item.get('depart')),float(item.get('arrival')))
    return records


def main():
    archive=DATA/'diagnostics/reconciled-am-100'
    with gzip.open(archive/'paired-route-audit.json.gz','rt') as stream:
        audit=json.load(stream)
    selected={idx:local for idx,purpose,local,peak in audit['moved'] if purpose=='work' and peak}
    baseline=DATA/'diagnostics/expanded-tls-sensitivity'
    future=archive
    trip_path=Path(sys.argv[1]) if len(sys.argv)>1 else future/'trips-out.xml.gz'
    before=trip_records(baseline/'trips-out.xml.gz',selected)
    after=trip_records(trip_path,selected)
    exclude=teleported(baseline/'sumo.log.gz')|teleported(future/'sumo.log.gz')
    groups={}
    # Paired departure schedules are identical, so arrival-time differences
    # include modeled insertion delay even when actual departures differ.
    for group,ids in (('all',set(selected)),('paloAltoWorkplace',{i for i in selected if selected[i]})):
        matched=[i for i in ids if before.get(i,(-1,-1))[1]>=0 and after.get(i,(-1,-1))[1]>=0 and i not in exclude]
        differences=[(after[i][1]-before[i][1])/60 for i in matched]
        groups[group]={'scheduled':len(ids),'baselineInserted':sum(before.get(i,(-1,-1))[0]>=0 for i in ids),
                       'futureInserted':sum(after.get(i,(-1,-1))[0]>=0 for i in ids),
                       'baselineArrived':sum(before.get(i,(-1,-1))[1]>=0 for i in ids),
                       'futureArrived':sum(after.get(i,(-1,-1))[1]>=0 for i in ids),
                       'matched':len(matched),'meanMinutesChange':round(mean(differences),3) if differences else None,
                       'medianMinutesChange':round(median(differences),3) if differences else None}
    with gzip.open(future/'route-origins.json.gz','rt') as stream:
        origins=json.load(stream)
    inserted=set()
    opener=gzip.open if trip_path.suffix=='.gz' else open
    with opener(trip_path,'rb') as stream:
        for item in children(stream):
            if float(item.get('depart'))>=0:
                inserted.add(int(item.get('id')))
    missed=Counter(origin for ident,origin in enumerate(origins) if ident not in inserted)
    report={'neverInsertedByOrigin':missed.most_common(),'baseline':'am-0','future':'am-reconciled-100','groups':groups,
            'routePairsVerified':audit['verifiedRoutePairs']}
    target=ROOT/'research/diagnostics/reconciled-paired-trips.json'
    target.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
