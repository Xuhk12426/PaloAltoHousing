"""Snap external demand to reference-matched through routes rather than nearby local streets."""
import json
import math
import re
from acquire_data import ROOT
from export_traffic import names_from_osm
from prepare_network import WORK

def verified_portals(net,allowed,anchors_path=None,osm_path=None):
    anchors=json.loads((anchors_path or (ROOT/'simulation/gateways.json')).read_text())
    refs=names_from_osm(osm_path or (WORK/'region.osm'))
    grouped={}
    for e in net.getEdges():
        if e.getID() not in allowed or e.getLength()<120 or e.getType().endswith('_link'):continue
        if e.getSpeed()<12:continue
        m=re.match(r'^-?(\d+)',e.getID())
        if not m: continue
        for ref in re.findall(r'\d+',refs.get(m[1],('',''))[1]):
            grouped.setdefault(ref,[]).append(e)
    output={}
    # Classify each directed approach by whether its orientation moves toward
    # the Palo Alto study core. Quadrant-wide compass assumptions misclassify
    # curved and north/south freeway segments in an expanded irregular region.
    core=net.convertLonLat2XY(-122.08,37.42)
    for key,points in anchors.items():
        origins,destinations=[],[]
        for lon,lat,ref in points:
            x,y=net.convertLonLat2XY(lon,lat)
            dirs=[{},{}]
            for e in grouped.get(ref,[]):
                coords=e.getShape()
                # The long edge itself can pass through the anchor between vertices.
                distance=min(to_segment(x,y,*a,*b) for a,b in zip(coords,coords[1:]))
                if distance>3600:continue
                ax,ay=coords[0]
                bx,by=coords[-1]
                direction=0 if (bx-ax)*(core[0]-(ax+bx)/2)+(by-ay)*(core[1]-(ay+by)/2)>0 else 1
                # One representative edge per OSM way per anchor avoids
                # treating consecutive fragments of a single highway as
                # independent regional gateways. Parallel one-way carriageways
                # remain separate because they have distinct OSM way IDs.
                base=re.match(r'^-?(\d+)',e.getID())
                if not base:continue
                score=distance+(250 if e.getLaneNumber()==1 else 0)
                old=dirs[direction].get(base[1])
                if old is None or score<old[0]:dirs[direction][base[1]]=(score,e.getID())
            for results,acc in zip(dirs,(origins,destinations)):
                acc.extend(id for _,id in sorted(results.values())[:4])
        output[key]=(list(dict.fromkeys(origins)),list(dict.fromkeys(destinations)))
        assert all(output[key]),key
    return output

def to_segment(x,y,ax,ay,bx,by):
    dx,dy=bx-ax,by-ay
    t=min(1,max(0,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy or 1)))
    return math.hypot(x-ax-dx*t,y-ay-dy*t)
