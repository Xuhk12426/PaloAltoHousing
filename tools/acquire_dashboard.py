"""Retrieve the public Power BI housing dashboard's published visual queries."""
from concurrent.futures import ThreadPoolExecutor
import json
from urllib.request import Request,urlopen
from uuid import uuid4
from acquire_data import CACHE

PUBLIC_REPORT='6055b8e0-397b-4059-b397-d7629f795b12'
HOST='https://wabi-us-gov-iowa-api.analysis.usgovcloudapi.net'
META=f'{HOST}/public/reports/{PUBLIC_REPORT}/modelsAndExploration?preferReadOnlySession=true'
QUERY=f'{HOST}/public/reports/querydata?synchronous=true'

def read_public(url,body=None):
    headers={'X-PowerBI-ResourceKey':PUBLIC_REPORT,'ActivityId':str(uuid4()),'RequestId':str(uuid4()),
       'Origin':'https://app.powerbigov.us','Accept':'application/json','Content-Type':'application/json'}
    request=Request(url,headers=headers,data=json.dumps(body).encode() if body else None)
    with urlopen(request,timeout=28) as response:
        return json.load(response)

def main():
    cache=CACHE/'dashboard-meta.json'
    model=json.loads(cache.read_text()) if cache.exists() else read_public(META)
    cache.write_text(json.dumps(model))
    dataset=model['models'][0]
    explore=model['exploration']
    section=next(s for s in explore['sections'] if s['displayName']=='Multi-Family')
    work=[]
    for visual in section['visualContainers']:
        config=json.loads(visual['config'])
        values=config.get('singleVisual',{}).get('projections',{}).get('Values',[])
        if not values or not visual.get('query'):continue
        name=values[0]['queryRef']
        if any(t in name for t in ('Pipeline by Status & Affordability.Total','MF Pipeline.Site Address','TimeStamp.Last Updated')):
            work.append((name,config['name'],json.loads(visual['query'])))
    def fetch(item):
        name,id,query=item
        path=CACHE/f'dashboard-visual-{id}.json'
        if path.exists():return
        body={'version':'1.0.0','queries':[{'Query':query,'QueryId':'','ApplicationContext':{
            'DatasetId':dataset['dbName'],'Sources':[{'ReportId':str(explore['reportId']),'VisualId':id}]}}],
            'cancelQueries':[],'modelId':dataset['id']}
        try:
            result=read_public(QUERY,body)
            path.write_text(json.dumps({'name':name,'result':result}))
            print(name,str(result)[:240],flush=True)
        except Exception as e:
            print(name,e,flush=True)
    with ThreadPoolExecutor(4) as pool:list(pool.map(fetch,work))

if __name__=='__main__':main()
