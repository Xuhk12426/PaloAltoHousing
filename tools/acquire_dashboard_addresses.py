"""Resolve dashboard-only locations through Palo Alto's published address points."""
from urllib.parse import urlencode
import json
from acquire_data import CACHE,GIS,download

ADDRESSES={0:(2731,'BYRON'),14:(824,'SAN ANTONIO'),19:(3705,'CAMINO'),36:(3300,'CAMINO'),
           38:(3350,'BAYSHORE'),43:(156,'CALIFORNIA')}

def main():
    result={}
    for index,(number,name) in ADDRESSES.items():
        q={'where':f"SNO = {number} AND UPPER(NAME_BASE) LIKE '%{name}%'",'outFields':'SNO,NAME_FULL,ADDRESS_FULL',
           'outSR':4326,'f':'geojson'}
        file=download(f'dash-address-{index}.json',GIS+'Address_Points_Share/FeatureServer/0/query?'+urlencode(q))
        rows=json.loads(file.read_text()).get('features',[])
        if rows:
            result[str(index)]=rows[0]['geometry']['coordinates']
            print(index,result[str(index)],flush=True)
        else:print(index,'No matching city address point',flush=True)
    (CACHE/'dashboard-addresses.json').write_text(json.dumps(result))

if __name__=='__main__':main()
