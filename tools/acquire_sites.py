"""Resolve a small Housing Element appendix sample against city address points."""
import json
from urllib.parse import urlencode
from acquire_data import CACHE, GIS, download

ADDRESSES=[('555 University Avenue','120-03-024',5,'Office'),('444 Cowper Street','120-15-014',4,'Surface parking'),
 ('840 Emerson Street','120-28-037',19,'Surface parking'),('960 High Street','120-28-093',12,'One-story office'),
 ('429 Acacia Avenue','132-38-069',14,'One-story commercial'),('111 Homer Avenue','120-27-046',4,'Auto body shop')]
points=[]
for i,(address,apn,capacity,prior) in enumerate(ADDRESSES):
    number,street,*_=address.split()
    q={'where':f"SNO = {int(number)} AND UPPER(NAME_BASE) = '{street.upper()}'", 'outFields':'PARCEL_ID,ADDRESS_FULL,NAME_FULL,SNO','outSR':4326,'f':'geojson'}
    url=GIS+'Address_Points_Share/FeatureServer/0/query?'+urlencode(q)
    result=json.loads(download(f'site-address-{i}.json',url).read_text()).get('features',[])
    matches=[r for r in result if r.get('geometry') and str(r['properties']['SNO']).strip()==address.split()[0]]
    if not matches:
        print('Missing city point',address,len(result))
        continue
    points.append({'id':f'site-{i}','name':address,'address':address,'capacity':capacity,
        'parcel':apn,'prior':prior,'coordinates':matches[0]['geometry']['coordinates'],'status':'potential'})
(CACHE/'potential-sites.json').write_text(json.dumps(points))
print(len(points),'candidate sites resolved')
