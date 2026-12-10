"""Make passenger road networks from the regional OSM extract."""
import argparse
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import osmium
from acquire_data import ROOT, CACHE

HIGHWAYS = {'motorway', 'trunk', 'primary', 'secondary','tertiary'}
LOCAL = {'residential', 'unclassified', 'living_street'}
REGION = (-122.26,37.28,-121.88,37.55)
DETAIL = (-122.21,37.395,-122.101,37.476)
SMOKE = (-122.175,37.410,-122.117,37.451)
WORK = ROOT/'simulation/work'

def within(x,y,box):
    return box[0]<=x<=box[2] and box[1]<=y<=box[3]

class Roads(osmium.SimpleHandler):
    def __init__(self, bounds):
        super().__init__()
        self.bounds=bounds
        self.ways={}
        self.nodes={}
        self.restrictions=[]
        self.signals={}
    def node(self,node):
        if node.tags.get('highway') in {'traffic_signals','stop','give_way'}:
            if within(node.location.lon,node.location.lat,self.bounds):
                self.signals[node.id] = dict(node.tags)
    def way(self,way):
        highway=way.tags.get('highway','')
        if highway.removesuffix('_link') not in HIGHWAYS and highway not in LOCAL:
            return
        points=[(n.ref,n.lon,n.lat) for n in way.nodes if n.location.valid()]
        region=DETAIL if highway in LOCAL and self.bounds==REGION else self.bounds
        if len(points)!=len(way.nodes) or not any(within(x,y,region) for _,x,y in points):
            return
        self.nodes.update({i:(x,y) for i,x,y in points})
        self.ways[way.id]=([i for i,x,y in points],dict(way.tags))
    def relation(self,rel):
        if rel.tags.get('type')=='restriction':
            members=[(m.type,m.ref,m.role) for m in rel.members]
            if all(ref in (self.ways if kind=='w' else self.nodes) for kind,ref,_ in members):
                self.restrictions.append((rel.id,members,dict(rel.tags)))

def save_osm(roads,path):
    tree=ET.Element('osm',version='0.6',generator='Palo Alto Housing Atlas')
    for i,(x,y) in sorted(roads.nodes.items()):
        elem=ET.SubElement(tree,'node',id=str(i),lon=str(x),lat=str(y))
        for key,value in roads.signals.get(i,{}).items():
            ET.SubElement(elem,'tag',k=key,v=value)
    for i,(refs,tags) in sorted(roads.ways.items()):
        elem=ET.SubElement(tree,'way',id=str(i))
        for ref in refs: ET.SubElement(elem,'nd',ref=str(ref))
        for key,value in tags.items(): ET.SubElement(elem,'tag',k=key,v=value)
    for i,members,tags in roads.restrictions:
        elem=ET.SubElement(tree,'relation',id=str(i))
        for kind,ref,role in members:
            ET.SubElement(elem,'member',type={'w':'way','n':'node','r':'relation'}[kind],ref=str(ref),role=role)
        for key,value in tags.items(): ET.SubElement(elem,'tag',k=key,v=value)
    ET.ElementTree(tree).write(path,encoding='utf-8',xml_declaration=True)

def make_network(name, bounds):
    WORK.mkdir(exist_ok=True)
    osm=WORK/f'{name}.osm'
    net=WORK/f'{name}.net.xml'
    if not osm.exists():
        roads=Roads(bounds)
        roads.apply_file(str(CACHE/'roads-fr.osm'),locations=True)
        save_osm(roads,osm)
        print(name,len(roads.nodes),len(roads.ways),len(roads.restrictions),flush=True)
    with (WORK/f'{name}-netconvert.log').open('w') as log:
        subprocess.run(['netconvert','--osm-files',str(osm),'-o',str(net),
            '--keep-edges.by-vclass','passenger','--geometry.remove','true',
            '--ramps.guess','true','--tls.join','true','--remove-edges.isolated','true',
            '--output.street-names','true','--precision','4'],stdout=log,stderr=subprocess.STDOUT,check=True)
    print(net,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    make_network('smoke' if args.smoke else 'region',SMOKE if args.smoke else REGION)
