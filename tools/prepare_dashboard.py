"""Decode the public multifamily dashboard's published visual results."""
import json
from collections import Counter
from acquire_data import ROOT,CACHE

MEASURES={
 'Total Pipeline Units':'active','Total Under Planning Review Units':'proposed',
 'Total Entitlement Complete Units':'approved','Total Building Permit Issued Units':'permitted',
 'Total Construction Complete Units':'completed',
}
STATUS={'Under Planning Review':'proposed','Entitlement Complete':'approved',
        'Building Permit Issued':'permitted','Construction Complete':'completed'}

def read_dashboard():
    cards={}
    projects=[]
    for p in sorted(CACHE.glob('dashboard-visual-*.json')):
        v=json.loads(p.read_text())
        ds=v['result']['results'][0]['result']['data']['dsr']['DS'][0]
        data=ds['PH'][0]['DM0']
        if v['name'].startswith('Min(TimeStamp.'):
            cards['asOf']=data[0]['M0'].removeprefix('Last Updated: ')
        elif v['name'].startswith('MF Pipeline.'):
            schema=data[0]['S']
            prev=[None]*len(schema)
            for record in data:
                changed=iter(record.get('C',[]))
                row=[]
                for i in range(len(schema)):
                    if record.get('R',0)&(1<<i):value=prev[i]
                    elif record.get('Ø',0)&(1<<i):value=None
                    else:value=next(changed)
                    row.append(value)
                assert next(changed,None) is None
                prev=row
                decoded=[ds['ValueDicts'][f['DN']][value] if 'DN' in f and value is not None else value for f,value in zip(schema,row)]
                very_low,low,moderate,market,status,total,address,remedy=decoded
                assert total>0 and address
                projects.append({'address':address,'status':STATUS[status],'gross':total,
                    'veryLow':very_low,'low':low,'moderate':moderate,'aboveModerate':market,'buildersRemedy':remedy=='Yes'})
        else:
            suffix=v['name'].rsplit('.',1)[1]
            if suffix in MEASURES:cards[MEASURES[suffix]]=data[0]['M0']
    assert len(cards)==6 and projects
    totals=Counter()
    for r in projects:totals[r['status']]+=r['gross']
    for stage,value in totals.items():assert abs(cards[stage]-value)<=1,(cards,totals)
    assert cards['active']==sum(cards[k] for k in ('proposed','approved','permitted'))
    return {'cards':cards,'projects':projects,'listedTotals':dict(totals)}

if __name__=='__main__':
    dashboard=read_dashboard()
    (ROOT/'data/processed/dashboard.json').write_text(json.dumps(dashboard,indent=2,ensure_ascii=False))
    print(dashboard['cards'])
    for i,p in enumerate(dashboard['projects']):
        print(i,p['status'],p['gross'],[p['veryLow'],p['low'],p['moderate'],p['aboveModerate']],p['address'])
