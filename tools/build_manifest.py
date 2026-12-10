"""Record version, provenance and checksums without shipping the raw cache."""
from hashlib import file_digest
import json
from pathlib import Path
from acquire_data import ROOT,CACHE,CORE,CITY,PLANNING

GROUPS={
 'main24.gz':'lodes','aux24.gz':'lodes','xwalk.gz':'lodes','roads-fr.osm':'osm','boundary-gis.json':'boundary',
 'apr23.pdf':'apr23','apr24.pdf':'apr24','apr25.pdf':'apr25','housing-element.pdf':'element','site-inventory.pdf':'element',
 '3150-ceqa.pdf':'city','census-places.zip':'tiger','acs-reporter.json':'acs','water001.zip':'tiger','water081.zip':'tiger','water085.zip':'tiger',
 'caltrans.xlsx':'caltrans','caltrans-peak.xlsx':'caltrans','vta-monitor.pdf':'vta','mtc-tm1.html':'mtc','vitals.html':'vitals','pems.html':'pems'
}
details={r['key']:r for r in json.loads((ROOT/'research/sources.json').read_text())}
items=[]
for name,group in GROUPS.items():
    p=CACHE/(name+'.source.json')
    if p.exists():
        meta=json.loads(p.read_text())
        items.append(details[group]|{'file':name,'reference':details[group]['url']}|meta)
for p in sorted(CACHE.glob('site-address-*.json.source.json')):
    meta=json.loads(p.read_text())
    items.append({'agency':'City of Palo Alto GIS','title':'Address point lookup','coverage':'Candidate site coordinates','format':'GeoJSON',
                  'kind':'Recorded geography','usage':'Public GIS', 'limitation':'Point location represents the addressed site.', 'file':p.name.removesuffix('.source.json')}|meta)
for p in sorted(CACHE.glob('dashboard-visual-*.json')):
    record=json.loads(p.read_text())
    items.append(details['dashboard']|{'title':record['name'],'file':p.name,'retrieved':'2026-12-10',
       'date':'November 2026','requestMethod':'POST','requestScript':'tools/acquire_dashboard.py',
       'url':'https://wabi-us-gov-iowa-api.analysis.usgovcloudapi.net/public/reports/querydata?synchronous=true',
       'format':'Published Power BI visual JSON','reference':details['dashboard']['url'],
       'bytes':p.stat().st_size,'sha256':file_digest(p.open('rb'),'sha256').hexdigest()})
for kind in ('status','type'):
    p=CACHE/f'{kind}-records.json'
    if p.exists():
        items.append(details['city']|{'file':p.name,'retrieved':'2026-12-10','url':CITY+'/ocmaps/layer',
            'requestMethod':'POST','requestScript':'tools/acquire_projects.py','bytes':p.stat().st_size,
            'sha256':file_digest(p.open('rb'),'sha256').hexdigest(),'reference':PLANNING})
outputs=[]
for p in sorted((ROOT/'data/processed').rglob('*.json')):
    with p.open('rb') as handle:
        outputs.append({'file':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':file_digest(handle,'sha256').hexdigest()})
(ROOT/'research/dataset_manifest.json').write_text(json.dumps({'inputs':items,'processed':outputs},indent=2,ensure_ascii=False)+'\n')
