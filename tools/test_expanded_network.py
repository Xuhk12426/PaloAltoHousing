"""Lightweight OD/gateway/simulation smoke test; not a traffic calibration."""
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from acquire_data import ROOT
from run_simulations import load_network, zone_edges, network_file


def run(args,log):
    with log.open('w') as f:
        subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,check=True)


def main():
    work=ROOT/'simulation/work/expanded'
    work.mkdir(parents=True,exist_ok=True)
    net,allowed=load_network('expanded')
    data=json.loads((ROOT/'data/processed/commutes-expanded.json').read_text())
    zones=zone_edges(net,allowed,data['zones'],True,'expanded')
    missing_zones=sorted(set(data['zones'])-set(zones))
    if missing_zones:
        detail={z:data['zones'][z] for z in missing_zones}
        raise RuntimeError(f'{len(missing_zones)} Census travel zones have no accessible edge: {detail}')
    routes=[]
    for a,b,n in sorted(data['flows'],key=lambda x:-x[2]):
        if a not in zones or b not in zones or a==b:continue
        source=zones[a][0][0];dest=zones[b][1][0]
        if source==dest:continue
        routes.append((a,b,n,source,dest))
        if len(routes)>=250:break
    trips=ET.Element('trips')
    for i,(_,_,_,source,dest) in enumerate(routes):
        ET.SubElement(trips,'trip',id=f't{i}',depart=str(i*2),type='car',**{'from':source,'to':dest})
    trip_file=work/'expanded-smoke.trips.xml';ET.ElementTree(trips).write(trip_file)
    route_file=work/'expanded-smoke.routes.xml'
    run(['duarouter','-n',str(network_file('expanded')),'-r',str(trip_file),'-o',str(route_file),
         '--ignore-errors','true','--routing-algorithm','astar','--seed','367'],work/'expanded-smoke-router.log')
    rr=ET.parse(route_file).getroot()
    valid=[x for x in rr.findall('vehicle') if x.find('route') is not None]
    if not valid:raise RuntimeError('No sample OD trips routed')
    additional=work/'expanded-smoke.add.xml'
    add=ET.Element('additional')
    ET.SubElement(add,'vType',id='car',vClass='passenger',speedFactor='1.0')
    ET.ElementTree(add).write(additional)
    run(['sumo','-n',str(network_file('expanded')),'-r',str(route_file),'-a',str(additional),
         '--begin','0','--end','900','--seed','367','--no-step-log','true',
         '--time-to-teleport','600','--max-depart-delay','-1',
         '--tripinfo-output',str(work/'expanded-smoke.tripinfo.xml'),
         '--tripinfo-output.write-unfinished','true','--summary-output',str(work/'expanded-smoke.summary.xml'),
         '--summary-output.period','60','--mesosim','true','--meso-interpolate-pos','true',
         '--meso-junction-control','true','--meso-junction-control.limited','true','--meso-tls-penalty','1'],
         work/'expanded-smoke-sumo.log')
    trips_out=ET.parse(work/'expanded-smoke.tripinfo.xml').getroot()
    summary=ET.parse(work/'expanded-smoke.summary.xml').getroot()[-1].attrib
    report={'network':'candidate-expanded','networkSha256':__import__('hashlib').sha256(network_file('expanded').read_bytes()).hexdigest(),
        'zoneCount':len(zones),'gatewayEdges':{k:{'origin':len(v[0]),'destination':len(v[1])} for k,v in zones.items() if k in {'NW','NE','SE','SW'}},
        'sampleOdPairs':len(routes),'routedSampleTrips':len(valid),'routeFailures':len(routes)-len(valid),
        'completedSampleTrips':len(trips_out),'sampleWindowSeconds':900,
        'finalSummary':summary,'limitation':'250 high-volume OD pairs at a deliberately short test horizon; this verifies compressed-network loading, gateways and routing only. It cannot assess peak queues, insertion shares or congestion calibration.'}
    out=ROOT/'research/diagnostics/expanded-network-smoke.json'
    out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
