"""Simplify Census water and place names and record public reference data."""
import json
import subprocess
from shapely.geometry import shape,box
from openpyxl import load_workbook
from acquire_data import CACHE,ROOT

def read_shape(name):
    path=CACHE/name
    return json.loads(subprocess.check_output(['ogr2ogr','-f','GeoJSON','-t_srs','EPSG:4326','/vsistdout/',f'/vsizip/{path}']))['features']

def main():
    extent=box(-122.38,37.21,-121.78,37.72)
    water=[]
    for n in ('001','081','085'):
        for f in read_shape(f'water{n}.zip'):
            geom=shape(f['geometry']).intersection(extent).simplify(.00014,preserve_topology=True)
            for p in (list(geom.geoms) if hasattr(geom,'geoms') else [geom]):
                if p.geom_type=='Polygon' and p.area>0.00000003:
                    water.append([[[round(x,6),round(y,6)] for x,y in ring.coords] for ring in [p.exterior,*p.interiors]])
    wanted={'Palo Alto','East Palo Alto','Menlo Park','Redwood City','Woodside','Atherton','Portola Valley','Los Altos','Mountain View','Sunnyvale','Cupertino','Santa Clara','San Jose','Fremont','Newark','Union City','San Mateo','Belmont','San Carlos','Milpitas','Los Altos Hills','Stanford'}
    places=[]
    for f in read_shape('census-places.zip'):
        name=f['properties']['NAME']
        if name not in wanted: continue
        geom=shape(f['geometry'])
        if not extent.contains(geom.representative_point()):continue
        xy=geom.representative_point()
        places.append([name,round(xy.x,6),round(xy.y,6)])
    acs=json.loads((CACHE/'acs-reporter.json').read_text())['data']['16000US0655282']
    acs={k:v['estimate'] for k,v in acs.items()}
    context={'water':water,'places':places,'acs':acs}
    (ROOT/'data/processed/context.json').write_text(json.dumps(context,separators=(',',':')))
    for file in ('caltrans','caltrans-peak'):
        sheet=load_workbook(CACHE/f'{file}.xlsx',read_only=True).worksheets[1]
        print(file)
        for row in sheet.values:
            if row[3] in ('SCL','SM','ALA') and row[1] in ('084','101','280','880','237','082'):
                if file=='caltrans' and any(s in ' '.join(map(str,row)).upper() for s in ('OREGON','EMBARCADERO','UNIVERSITY AV','MARSH RD','DUMBARTON','SAN ANTONIO','PAGE MILL')):
                    print(row)
                if file=='caltrans-peak' and row[1] in ('084','101') and (row[3],round(row[5],1)) in {('SCL',52.2),('SCL',51.7),('SM',0.3),('SM',4.5),('ALA',0.5)}:
                    print(row)

if __name__=='__main__':main()
