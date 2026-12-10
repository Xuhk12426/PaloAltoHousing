"""Read the City of Palo Alto's public planning map and its linked project pages."""
from concurrent.futures import ThreadPoolExecutor
import json
from urllib.parse import urljoin
from urllib.request import Request,urlopen
from acquire_data import CACHE,CITY,PLANNING,download

MAPS={'type':'199ac5d5-0b36-4558-97af-01b7f3d6e493','status':'689f0a3b-9bcf-4c95-964a-3bdd70e8c8b1'}
EMPTY='00000000-0000-0000-0000-000000000000'

def map_rows(kind):
    cache=CACHE/f'{kind}-records.json'
    if not cache.exists():
        m=json.loads(download(kind+'-map.json',CITY+'/ocmaps/get/'+MAPS[kind]).read_text())['map']
        body=json.dumps(dict(MapId=m['id'],Bounds='37.31,-122.29,37.52,-122.09',IdList=[x['Id'] for x in m['layer']],LanguageCode='en-US',RefreshResults=True,UniqueId=None)).encode()
        request=Request(CITY+'/ocmaps/layer',data=body,headers={'Content-Type':'application/json; charset=utf-8','Referer':PLANNING})
        with urlopen(request,timeout=30) as response: cache.write_bytes(response.read())
    return json.loads(cache.read_text())['layerItems']

def housing_items():
    return {a['ContentId']:a for a in map_rows('type') if a['Name'] in {'Mixed Use Projects','Residential Projects'}}

def marker(item):
    try:
        path=download('marker-'+item['ContentId']+'.json', CITY+'/ocapi/get/markerinfo/'+item['ContentId']+'/en-US?mainContentId='+EMPTY,timeout=25)
        return json.loads(path.read_text())
    except Exception as e:
        print(item['ContentTitle'],e,flush=True)
        return {}

if __name__=='__main__':
    map_rows('status')
    items=list(housing_items().values())
    with ThreadPoolExecutor(8) as pool:
        results=list(pool.map(marker,items))
    print('Marker responses',len(results),str(next((x for x in results if x),{}))[:750])
    def page(pair):
        item,meta=pair
        data=meta.get('markerInfo',meta)
        url=data.get('Link') or data.get('Url') or data.get('url') or data.get('ContentUrl') or data.get('contentUrl')
        if url:
            try: download('page-'+item['ContentId']+'.html',urljoin(CITY,url),timeout=30)
            except Exception as e: print(item['ContentTitle'],e,flush=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(page,zip(items,results)))
