"""Cache public inputs. Run with the configured Cloud network access."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/cache'
CITY = 'https://www.paloalto.gov'
PLANNING = CITY + '/Departments/Planning-Development-Services/Current-Planning/Projects'
GIS = 'https://services6.arcgis.com/evmyRZRrsopdeog7/arcgis/rest/services/'
LODES = 'https://lehd.ces.census.gov/data/lodes/LODES8/ca/'
POLICY = CITY + '/City-Hall/Housing/Housing-Policies-Projects'
APR_PATH = CITY + '/files/assets/public/v/1/planning-amp-development-services/'
CENSUS = 'https://www2.census.gov/geo/tiger'
SOURCES = {
    'projects.html': PLANNING,
    'housing.html': CITY+'/City-Hall/Housing',
    'policy.html': POLICY,
    'city-address.json': GIS+'Street_Address/FeatureServer?f=json',
    'city-projects.json': GIS+'PublicProjectData1/FeatureServer?f=json',
    'boundary.json': GIS+'CityBoundary/FeatureServer/0/query?' + urlencode(dict(where='1=1',outFields='*',f='geojson',outSR=4326)),
    'apr23.pdf': APR_PATH+'2023-annual-housing-element-progress-report.pdf',
    'apr24.pdf': APR_PATH+'housing-element/housing-element_2023_2031/paloalto2024_revised.pdf',
    'apr25.pdf': APR_PATH+'housing-element/housing-element_2023_2031/2025-housing-element-progress-report.pdf',
    'state-apr.html':'https://www.hcd.ca.gov/housing-open-data-tools/apr-dashboard',
    'caltrans.xlsx':'https://dot.ca.gov/-/media/dot-media/programs/traffic-operations/documents/census/2024/2024-traffic-volumes-ca-a11y.xlsx',
    'caltrans-peak.xlsx':'https://dot.ca.gov/-/media/dot-media/programs/traffic-operations/documents/census/2024/2024-ca-peak-hours-a11y.xlsx',
    'lodes-od.html': LODES+'od/',
    'xwalk.gz': LODES+'ca_xwalk.csv.gz',
    'census-places.zip': CENSUS+'/GENZ2024/shp/cb_2024_06_place_500k.zip',
    'vta.html':'https://www.vta.org/programs/congestion-management-program',
    'mtc.html':'https://mtc.ca.gov/planning/transportation/transportation-modeling',
    'sm.html':'https://www.smcgov.org/gis',
    'osm-index.html':'https://download.openstreetmap.fr/extracts/north-america/us/',
}
BOUNDS = (37.28,-122.28,37.58,-121.86)
def road_url(host, bounds=BOUNDS):
    box=','.join(map(str,bounds))
    query=f'[out:xml][timeout:90];(way["highway"~"^(motorway|trunk|primary|secondary|tertiary)(_link)?$"]({box});way["highway"~"^(residential|unclassified|living_street)$"](37.395,-122.197,37.475,-122.105););(._;>;);out body;'
    return host+'?'+urlencode({'data':query})
SOURCES['roads-fr.osm'] = road_url('https://overpass.openstreetmap.fr/api/interpreter')
SOURCES['test.osm'] = road_url('https://overpass-api.de/api/interpreter',(37.41,-122.16,37.44,-122.12))

SOURCES.update({
    'main24.gz': LODES+'od/ca_od_main_JT00_2024.csv.gz',
    'aux24.gz': LODES+'od/ca_od_aux_JT00_2024.csv.gz',
    'boundary-gis.json': GIS+'CityofPaloAltoBoundary/FeatureServer/0/query?'+urlencode(dict(where='1=1',outFields='*',f='geojson',outSR=4326)),
    'acs-reporter.json':'https://api.censusreporter.org/1.0/data/show/acs2024_5yr?table_ids=B08301,B19013,B25064,B08201&geo_ids=16000US0655282',
    'housing-element.pdf':APR_PATH+'housing-element/housing-element_2023_2031/palo-alto-housing-element.pdf',
    'site-inventory.pdf':CITY+'/files/assets/public/v/2/planning-amp-development-services/housing-element/housing-element_2023_2031/appendix-d-2023-2031-housing-element-site-inventory-updated-august-2026.pdf',
    '3150-ceqa.pdf':CITY+'/files/sharedassets/public/v/1/3150-el-camino-real-15183.pdf',
    'vta-monitor.pdf':'https://www.vta.org/sites/default/files/2026-02/2024_VTA_CMP_Monitoring_Report.pdf',
    'mtc-tm1.html':'https://github.com/BayAreaMetro/travel-model-one',
    'vitals.html':'https://vitalsigns.mtc.ca.gov/',
    'pems.html':'https://pems.dot.ca.gov/',
    'sm-data.html':'https://data.smcgov.org/',
})
for county in ('001','081','085'):
    SOURCES[f'water{county}.zip']=CENSUS+f'/TIGER2024/AREAWATER/tl_2024_06{county}_areawater.zip'
CORE=['main24.gz','aux24.gz','xwalk.gz','roads-fr.osm','boundary-gis.json','apr23.pdf','apr24.pdf','apr25.pdf',
      'housing-element.pdf','site-inventory.pdf','3150-ceqa.pdf','census-places.zip','acs-reporter.json','water001.zip','water081.zip','water085.zip','caltrans.xlsx','caltrans-peak.xlsx']

def download(name, url, timeout=120):
    target = CACHE / name
    if target.exists() and target.stat().st_size:
        return target
    target.parent.mkdir(parents=True,exist_ok=True)
    temp = target.with_suffix(target.suffix+'.part')
    with urlopen(Request(url,headers={'User-Agent':'PaloAltoHousing/1.0 (educational atlas)'}),timeout=timeout) as response, temp.open('wb') as output:
        shutil.copyfileobj(response,output)
    if name.endswith('.osm') and b'<osm' not in temp.open('rb').read(512):
        temp.unlink()
        raise ValueError('Response was not OSM XML')
    temp.replace(target)
    sidecar = {
        'url':url, 'retrieved':datetime.now(timezone.utc).date().isoformat(),
        'bytes':target.stat().st_size,
        'sha256':hashlib.file_digest(target.open('rb'),'sha256').hexdigest(),
    }
    target.with_suffix(target.suffix+'.source.json').write_text(json.dumps(sidecar, indent=2))
    return target

def fetch(name):
    try:
        path=download(name,SOURCES[name])
        print(name,path.stat().st_size,flush=True)
    except Exception as error:
        print(name,error,flush=True)

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('names',nargs='*',metavar='DATASET')
    args=parser.parse_args()
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch,args.names or CORE))
