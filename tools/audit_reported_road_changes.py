"""Reproduce the resident-reported 3,725-home AM edge measurements.

Reads retained SUMO edgeData only. It does not rerun or alter SUMO.
"""
import base64
import gzip
import json
import math
import struct
import sys
from pathlib import Path

from expanded_release import DATA, ROOT
from prepare_geographic_commutes import network_data

NETWORK=json.loads((DATA/'expanded-network.json').read_text())
EDGE_IDS=json.loads(gzip.decompress((DATA/'diagnostics/expanded-edge-ids.json.gz').read_bytes()))
NAMES=NETWORK['names'];EDGES=NETWORK['edges']

def read_bins(scenario):
    obj=json.loads((DATA/'expanded-playback'/f'{scenario}.json').read_text())
    raw=gzip.decompress(base64.b64decode(obj['edgeData']));offset=0;bins=[]
    for _ in obj['times']:
        n=struct.unpack_from('<I',raw,offset)[0];offset+=4;block={}
        for edge,exposure,speed,entered,starts in struct.iter_unpack('<IIHII',memoryview(raw)[offset:offset+n*18]):
            block[edge]=(exposure,speed,entered,starts)
        offset+=n*18;bins.append(block)
    if offset!=len(raw):raise ValueError('Unexpected packed edge data length')
    return obj,bins

def summarize(index,blocks):
    records=[block.get(index,(0,0,0,0)) for block in blocks]
    exposure=sum(row[0] for row in records)
    speed=sum(row[0]*row[1] for row in records)/exposure*.1*.621371 if exposure else None
    edge=EDGES[index];length=edge[3]
    return {'mph':round(speed,3) if speed is not None else None,'exposureS':exposure,
            'entriesStarts':sum(row[2]+row[3] for row in records),
            'linkTimeS':round(length/(speed*.44704),3) if speed and length else None,
            'intervalMph':[round(row[1]*.1*.621371,2) if row[0] else None for row in records],
            'intervalExposureS':[row[0] for row in records]}

def detail(index,before,after,netmeta):
    a=summarize(index,before);b=summarize(index,after);edge=EDGES[index];xy=edge[-1]
    longitude=NETWORK['origin'][0]+xy[0]/NETWORK['scale'];latitude=NETWORK['origin'][1]+xy[1]/NETWORK['scale']
    return {'edgeIndex':index,'sumoEdgeId':EDGE_IDS[index],'name':NAMES[edge[0]] or 'Unnamed road',
        'roadClassIndex':edge[1],'modelReferenceLimitMph':round(edge[2]*.621371,2),'lengthM':edge[3],
        'coordinate':[round(longitude,6),round(latitude,6)],'baseline':a,'future':b,
        'deltaMph':round(b['mph']-a['mph'],2) if a['mph'] is not None and b['mph'] is not None else None,
        'deltaLinkTimeS':round(b['linkTimeS']-a['linkTimeS'],2) if a['linkTimeS'] is not None and b['linkTimeS'] is not None else None,
        'sumoNetworkSpeedMps':netmeta.get(index,{}).get('speed')}

def main():
    _,before=read_bins('am-0');_,after=read_bins('am-reconciled-100')
    _,ids,meta,graph=network_data(DATA/'diagnostics/expanded.net.xml.gz')
    reverse=[[] for _ in graph]
    for a,links in enumerate(graph):
        for b in links:reverse[b].append(a)
    targets=[
        ('East Trimble Road · short 6 m link',70391),('East Trimble Road · queue approach',95663),
        ('East Trimble Road · posted 45 mph segment',163806),('Junction Avenue near East Trimble',21510),
        ('East Trimble approach segment',163807),
        ('Lakeshore Drive',162561),('Unnamed Mountain View interchange link',137463),
        ('US 101 link adjoining the Mountain View interchange segment',88810),
        ('Donohoe Street',8766),('Donohoe adjacent ramp',64560),('Chestnut Street',90366),
        ('Chestnut Street · upstream segment',90365),('Chestnut Street · downstream segment',65480),
        ('SR 84 approach near Chestnut Street',89352),('SR 84 short downstream segment',105311),
        ('Main Street',31835),('Main Street · severe existing queue upstream',21817),
        ('Parallel connection · severe existing queue',128386),('Main Street · next segment',31834),
        ('SR 84 nearby Main Street connection',89364),('Lean Avenue',11248),
        ('Lean Avenue west-side connection',87673)]
    cases={name:detail(i,before,after,meta) for name,i in targets}
    adjacency={}
    for label,index in targets:
        outgoing=sorted(set(graph[index]))
        incoming=sorted(set(reverse[index]))
        adjacency[label]={'incoming':[{'edgeIndex':i,'name':NAMES[EDGES[i][0]] or 'Unnamed'} for i in incoming],
                           'outgoing':[{'edgeIndex':i,'name':NAMES[EDGES[i][0]] or 'Unnamed'} for i in outgoing]}
    output={'comparison':'am-0 vs am-reconciled-100; 6:30–8:30 AM peak from retained packed SUMO edge measurements',
        'source':'data/processed/expanded-playback/am-0.json and am-reconciled-100.json edgeData',
        'units':'speeds mph; exposure vehicle-seconds; link travel time is length divided by exposure-weighted mean speed',
        'cases':cases,'passengerLaneAdjacency':adjacency,
        'interpretation':'The signed mph change is reproduced from eight retained 15-minute SUMO edge measurements and exposure. Peak delta is not causal or statistically significant. The reported 6–60 mph examples are not all alike: tiny links magnify a few seconds, while Donohoe and its connected US 101 ramp show sustained modelled queueing. Some surface-road reference limits are SUMO defaults because OSM has no maxspeed. Short-interval waves, static OSM-derived signals, one seed and absent detector validation limit interpretation.'}
    target=ROOT/'research/diagnostics/reported-road-change-audit.json'
    target.write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({'output':str(target),'cases':len(cases),'edgeAdjacencies':len(adjacency),'bytes':target.stat().st_size},indent=2))
    for name,item in cases.items():print(name,item['edgeIndex'],item['name'],item['deltaMph'],item['deltaLinkTimeS'])

if __name__=='__main__':main()
