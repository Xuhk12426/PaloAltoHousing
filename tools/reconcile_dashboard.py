"""Match reviewed city pages and coordinates to the November multifamily records."""
import json
from acquire_data import ROOT,CACHE,CITY
from acquire_projects import housing_items

PROCESSED=ROOT/'data/processed'
DASHBOARD=CITY+'/City-Hall/Housing#Dashboard'
CURRENT={'ac3c4501','038d99f1'}
DISCREPANCIES={
  '038d99f1':'The November 2026 dashboard reports 10 completed units at the combined Hamilton Avenue / Webster Court site. The earlier 565 Hamilton project page describes a 19-unit design on three parcels. The atlas counts the dashboard’s completed quantity once.',
  'ac3c4501':'The November 2026 dashboard lists 130 permitted units. The SUMO scenarios use the earlier documented 129-unit approval. See the city’s planning record for the entitlement.',
  '43c728f0':'The planning record describes 12 gross homes replacing eight, with 2 restricted homes. The city dashboard counts four net homes at this site.',
  '45555282':'The city project page’s description refers to 19 low-income units. The November 2026 dashboard categorizes 19 as moderate income. Verify the controlling recorded affordability agreement for eligibility.',
  '7356d1e2':'The November 2026 dashboard lists 110 homes complete. The project was designed for teachers and other eligible school staff. The dashboard counts 39 low-income units and 71 above moderate.',
  'e2a9ad03':'The November 2026 dashboard reports 50 homes complete, with 33 very-low-income units, 16 low-income units and one above-moderate unit. The planning page described the development as 100% affordable.',
  'bc3fad85':'The planning description specifies one moderate-income BMR home. The November 2026 dashboard reports three moderate-income units. The binding deed restriction requires separate verification.',
  '6f65ab78':'The November 2026 dashboard records 71 income-restricted homes and one above-moderate unit. The project application describes a 100% affordable development.',
  '75807afa':'The current dashboard records 55 permitted units at this address. The linked city page describes an earlier three-unit proposal. The atlas uses the latest dashboard record.',
}
VARIANTS={
 '1d58f976':' The November dashboard separately lists 96 units under review and 102 entitled at this address group. The atlas retains the specific 167-unit formal design reported in the 2025 APR.',
 'aa484784':' The November dashboard lists distinct 75- and 100-unit records across nearby addresses. The atlas retains the specific 175-unit formal design reported in the 2025 APR.',
 '59bfac3a':' The November dashboard lists 75 entitled at 200 Portage. The atlas retains the reviewed 91-unit design described in the city application record.',
}
def update(housing):
    path=PROCESSED/'dashboard.json'
    if not path.exists():return housing
    official=json.loads(path.read_text())
    assert official['cards']['asOf']=='November 2026' and len(official['projects'])==44, 'Update the project crosswalk for a new dashboard snapshot.'
    a_path=CACHE/'dashboard-addresses.json'
    points=json.loads(a_path.read_text()) if a_path.exists() else {}
    crosswalk=json.loads((ROOT/'research/dashboard_crosswalk.json').read_text())
    city_items=housing_items()
    projects={p['id']:p for p in housing['projects']}
    covered=set()
    for id,indices in crosswalk.items():
        rows=[official['projects'][i] for i in indices]
        first=rows[0]
        gross=sum(r['gross'] for r in rows)
        p=projects.get(id)
        if p is None:
            links=[]
            if id.startswith('dashboard-'):
                xy=points.get(str(indices[0]))
                name=first['address']
            else:
                item=next(v for k,v in city_items.items() if k.startswith(id))
                xy=[float(item['Lng']),float(item['Lat'])]
                name=item['ContentTitle']
                meta=json.loads((CACHE/f"marker-{item['ContentId']}.json").read_text())['markerInfo']
                links.append({'title':'City planning record for this location','url':meta['Link']})
            if not xy:continue
            p={'id':id,'name':name,'address':first['address'],'coordinates':xy,'gross':gross,'status':first['status'],
               'scenarioUnits':0,'scenarioGroup':'excluded-pending-review','net':None,'restricted':None,'description':'Palo Alto lists this address in its November 2026 multifamily dashboard.',
               'links':links,'docket':[],'note':None}
            projects[id]=p
        covered.update(indices)
        assert len({r['status'] for r in rows})==1
        p['status']=first['status']
        if id in CURRENT:p['gross']=gross
        if id=='ac3c4501':p['net']=130
        if id in {'dashboard-36','dashboard-38'}:
            p['scenarioUnits']=gross
            p['scenarioGroup']='expanded-gross-as-net-estimate'
        aff={}
        for k in ('veryLow','low','moderate','aboveModerate'):
            counts=[r[k] for r in rows if r[k] is not None]
            aff[k]=sum(counts) if counts else None
        p['dashboardAffordability']=aff
        p['dashboardUnits']=gross
        p['restricted']=sum(aff[k] or 0 for k in ('veryLow','low','moderate'))
        if id in DISCREPANCIES:p['note']=DISCREPANCIES[id]
        reported=sum(a or 0 for a in aff.values())
        if reported!=gross:
            p['note']=(p['note'] or '')+f' The dashboard’s published income-category counts add to {reported}, while its total for this site is {gross}.'
        if id=='7356d1e2':p['income']='Educators and eligible school staff; dashboard affordability counts below'
        p['links'].append({'title':'November 2026 multifamily dashboard','url':DASHBOARD})
    for id,note in VARIANTS.items():projects[id]['note']+=note
    # Coverage uses the official dashboard rows and amounts, including any net figures used there.
    active=sum(official['projects'][i]['gross'] for i in covered if official['projects'][i]['status']!='completed')
    official['activeAffordability']={k:sum(r[k] or 0 for r in official['projects'] if r['status']!='completed')
        for k in ('veryLow','low','moderate','aboveModerate')}
    official['mappedActiveUnits']=active
    official['mappedCompletedUnits']=sum(official['projects'][i]['gross'] for i in covered if official['projects'][i]['status']=='completed')
    official['mappedRows']=len(covered)
    official['totalRows']=len(official['projects'])
    official['activeCoverage']=active/official['cards']['active']
    housing['projects']=list(projects.values())
    housing['dashboard']={k:v for k,v in official.items() if k!='projects'}
    return housing
