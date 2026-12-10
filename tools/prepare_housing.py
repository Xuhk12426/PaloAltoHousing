"""Join human-reviewed city project records to official project coordinates."""
import csv
import json
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from shapely.geometry import shape
from acquire_data import ROOT,CACHE,CITY,SOURCES
from acquire_projects import housing_items
from reconcile_dashboard import update

def main():
    items=housing_items()
    projects=[]
    for row in csv.DictReader((ROOT/'research/project_review.tsv').open(),delimiter='\t'):
        item=next(v for k,v in items.items() if k.startswith(row['key']))
        id=item['ContentId']
        meta=json.loads((CACHE/f'marker-{id}.json').read_text())['markerInfo']
        page=BeautifulSoup((CACHE/f'page-{id}.html').read_bytes(),'html.parser').select_one('#main-content')
        texts=[' '.join(p.stripped_strings) for p in page.find_all('p')]
        paragraphs=[p for p in texts if len(p)>90 and re.match(r'(?i)(the county|a formal|request|major|site and design|an sb|the project|eight years|the housing authority)',p)]
        links=[{'title':'City project record','url':meta['Link']}]
        for a in page.find_all('a',href=True):
            title=' '.join(a.stripped_strings)
            if not re.search(r'plan set|project plans|approval letter|decision letter|rendering|design drawings|workforce housing',title,re.I): continue
            u=urljoin(CITY,a['href'])
            if u.startswith('https://') and all(v['url']!=u for v in links):
                links.append({'title':title,'url':u})
            if len(links)>=4: break
        addr=meta.get('Address') or {}
        address=(addr.get('Street') or item['ContentTitle']).strip()
        desc=(paragraphs[0] if paragraphs else meta['Description']) or ''
        desc=re.split(r'For More Information Contact',desc,maxsplit=1,flags=re.I)[0].strip()
        desc=re.sub(r'[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}', '',desc)
        entry={
            'id':row['key'],'name':item['ContentTitle'],'address':address,'status':row['status'],
            'coordinates':[float(item['Lng']),float(item['Lat'])],
            'description':desc[:1250],
            'links':links,'docket':list(dict.fromkeys(re.findall(r'\b\d{2}(?:PLN|BLD)-\d{5}\b',' '.join(texts))))[:8],
        }
        for k,v in row.items():
            if k not in {'key','status','scenario'}: entry[k]=int(v) if k in {'gross','restricted','net','stories','buildings'} and v.strip() else (v.strip() or None)
        entry['scenarioUnits']=(entry['net'] or 0) if row['scenario']=='yes' else 0
        entry['scenarioGroup']='verified-active' if row['scenario']=='yes' else 'excluded-pending-review'
        if row['key']=='780928da': entry['completed']='2025-12-11'
        if 'APR' in row['note']:
            y=23 if '2023 APR' in row['note'] else 24 if '2024 APR' in row['note'] else 25
            entry['links'].append({'title':f'20{y} city Annual Progress Report','url':SOURCES[f'apr{y}.pdf']})
        if row['key']=='3f8b8e46':
            entry['links'].append({'title':'July 2025 CEQA checklist and transportation analysis','url':SOURCES['3150-ceqa.pdf']})
        if row['key']=='7356d1e2':
            entry['links'].append({'title':'Santa Clara County educator housing project','url':'https://faf.santaclaracounty.gov/all-county-building-projects/capital-projects-planning-and-development/231-grant-educator-workforce-housing'})
        projects.append(entry)
    bounds=json.loads((CACHE/'boundary-gis.json').read_text())
    polys=[]
    for f in bounds['features']:
        if f['properties']['JURISDICTION']!='Palo Alto': continue
        geo=shape(f['geometry']).simplify(.000075,preserve_topology=True)
        parts=list(geo.geoms) if geo.geom_type=='MultiPolygon' else [geo]
        polys.extend([[[round(x,6),round(y,6)] for x,y in g.exterior.coords] for g in parts if g.area>.00000005])
    potential_path=CACHE/'potential-sites.json'
    sites=json.loads(potential_path.read_text()) if potential_path.exists() else []
    data={'potentialSites':sites,'snapshot':'December 10, 2026','projects':projects,'boundary':polys,'rhna':6086,
          'annual':[{'year':2023,'applications':518,'entitled':384,'permitted':269,'completed':193},
                    {'year':2024,'applications':2484,'entitled':267,'permitted':182,'completed':162},
                    {'year':2025,'applications':1117,'entitled':568,'permitted':174,'completed':148}]}
    data=update(data)
    projects=data['projects']
    for p in projects:
        assert p['gross']>0 and (p['restricted'] or 0)<=p['gross'] and (p['net'] or 0)<=p['gross']
        assert -122.25<p['coordinates'][0]<-122.08 and 37.36<p['coordinates'][1]<37.48
    assert len({p['id'] for p in projects})==len(projects)
    (ROOT/'data/processed/housing.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    print(len(projects),'projects',sum(p['gross'] for p in projects),'gross',sum(p['scenarioUnits'] for p in projects),'scenario net')

if __name__=='__main__':main()
