"""Match a few dated directional peak-hour counts to the frozen SUMO baseline."""
import json


import requests
from shapely.geometry import LineString, Point
from openpyxl import load_workbook
from expanded_release import DATA, ROOT, read
from prepare_resident_insights import decode

SERVICE = 'https://caltrans-gis.dot.ca.gov/arcgis/rest/services/CHhighway/SHN_Postmiles_Tenth/FeatureServer/0'
SITES = [
    (101,'SCL',48.103,'NB',('US‑101','US 101')),
    (237,'SCL',9.335,'WB',('SR‑237','CA 237')),
    (84,'SM',21.537,'SB',('SR‑84','Woodside Road')),
]


def main():
    workbook = load_workbook(ROOT/'data/cache/caltrans-peak.xlsx',read_only=True,data_only=True).worksheets[1]
    counts = { (int(r[1]),r[3],r[5]):r for r in list(workbook.values)[1:]}
    net = read(DATA/'expanded-network.json')
    run = read(DATA/'expanded-playback/am-0.json')
    observed = decode(run)
    positions = net['origin']
    scale = net['scale']
    result = []
    for route,county,pm,direction,road_names in SITES:
        row=counts[(route,county,pm)]
        where=(f"Route={route} AND County='{county}' AND Direction='{direction}' "
               f"AND PMPRefix='' AND PM BETWEEN {pm-.15} AND {pm+.15}")
        response=requests.get(SERVICE+'/query',params={'where':where,'f':'json','outSR':4326,
                                'outFields':'Route,PM,Direction,AlignCode'},timeout=15)
        response.raise_for_status()
        features=sorted(response.json()['features'],key=lambda item:item['attributes']['PM'])
        first,last=features[0],features[-1]
        lon0,lat0=first['geometry']['x'],first['geometry']['y']
        dx=last['geometry']['x']-lon0
        dy=last['geometry']['y']-lat0
        fraction=(pm-first['attributes']['PM'])/(last['attributes']['PM']-first['attributes']['PM'])
        x,y=lon0+dx*fraction,lat0+dy*fraction
        sign=-1 if direction in {'SB','WB'} else 1
        point=Point(x*.794,y)
        matches=[]
        for idx,(name,cls,speed,length,shape) in enumerate(net['edges']):
            label=net['names'][name]
            if label not in road_names or (route==101 and cls!=5) or (route==237 and cls<4):
                continue
            coords=[((positions[0]+a/scale)*.794,positions[1]+b/scale) for a,b in zip(shape[::2],shape[1::2])]
            ex=coords[-1][0]-coords[0][0]
            ey=coords[-1][1]-coords[0][1]
            if sign*(dx*.794*ex+dy*ey)<=0:
                continue
            meters=LineString(coords).distance(point)*111200
            if meters<80:
                matches.append((meters,idx,label))
        if not matches:
            result.append({'route':route,'postmile':pm,'status':'No name- and direction-matched modeled link within 80 m'})
            continue
        distance,idx,label=min(matches)
        starts=[(row[15]-6)*3600+i*900 for i in range(4)]
        data=[observed[run['times'].index(t)].get(idx,(0,0,0,0)) for t in starts if t in run['times']]
        modeled=sum(r[2] for r in data) if len(data)==4 else None
        result.append({'route':route,'county':county,'postmile':pm,'direction':direction,'edge':idx,
                       'label':label,'edgeMatchMeters':round(distance,1),'observedPeakHour':row[15],
                       'observedDay':row[16],'observedMonth':row[17],'observedYear':2000+int(row[9]),
                       'observedVehicles':row[11],'simulatedEntries':modeled,
                       'signedDifferencePercent':round(100*(modeled/row[11]-1),1) if modeled is not None else None,
                       'comparableModeledMinutes':15*len(data),
                       'postmileGeometry':[x,y],'nearbyDirectionalMatches':len(matches),
                       'sourcePostmilePoints':features,'station':row[7],'leg':row[8]})
    output={'source':SERVICE,'workbook':'https://dot.ca.gov/-/media/dot-media/programs/traffic-operations/documents/census/2024/2024-ca-peak-hours-a11y.xlsx',
            'scope':'Single-hour directional comparisons to nearest named, directional edge; a diagnostic, without adjustments to baseline traffic.',
            'sites':result}
    (ROOT/'research/diagnostics/reconciled-caltrans-audit.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
