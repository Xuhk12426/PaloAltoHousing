"""Build and audit the candidate SUMO road network from the saved OSM extract."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from sumolib import net as sumonet
from export_traffic import export_network
from prepare_network import WORK
from run_simulations import load_network
from acquire_data import ROOT

SOURCE=ROOT/'data/geography/expanded-region.osm.gz'
OSM=WORK/'expanded.osm'
NET=WORK/'expanded.net.xml'

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    WORK.mkdir(exist_ok=True)
    with gzip.open(SOURCE,'rb') as src, OSM.open('wb') as dst:
        while block:=src.read(1024*1024): dst.write(block)
    compressed=Path(str(NET)+'.gz')
    # network_file() prefers the compressed artifact. Remove it before a
    # rebuild so an old compressed net cannot shadow the new netconvert output.
    compressed.unlink(missing_ok=True)
    cmd=['netconvert','--osm-files',str(OSM),'-o',str(NET),
        '--keep-edges.by-vclass','passenger','--geometry.remove','true',
        '--ramps.guess','true','--tls.join','true','--remove-edges.isolated','true',
        '--output.street-names','true','--precision','4','--osm.turn-lanes','true',
        '--osm.lane-access','true','--osm.annotate-defaults','true']
    with (WORK/'expanded-netconvert.log').open('w') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    net=sumonet.readNet(str(NET),withInternal=False)
    edges=[e for e in net.getEdges() if e.allows('passenger')]
    _,connected=load_network('expanded')
    export_network(net,'expanded')
    bounds=[float('inf'),float('inf'),float('-inf'),float('-inf')]
    speeds={}
    types={}
    for e in edges:
        for x,y in e.getShape():
            lon,lat=net.convertXY2LonLat(x,y)
            bounds[0]=min(bounds[0],lon);bounds[1]=min(bounds[1],lat)
            bounds[2]=max(bounds[2],lon);bounds[3]=max(bounds[3],lat)
        cls=e.getType()
        speeds.setdefault(cls,{}).setdefault(round(e.getSpeed()*3.6,1),0)
        speeds[cls][round(e.getSpeed()*3.6,1)]+=1
        types[cls]=types.get(cls,0)+1
    uncompressed_hash=digest(NET)
    uncompressed_bytes=NET.stat().st_size
    with NET.open('rb') as src, compressed.open('wb') as raw_out:
        with gzip.GzipFile(fileobj=raw_out,mode='wb',compresslevel=6,mtime=0) as dst:
            while block:=src.read(1024*1024): dst.write(block)
    NET.unlink()
    report={
        'sourceOsmSha256':digest(SOURCE),'sourceBytes':SOURCE.stat().st_size,
        'networkSha256':uncompressed_hash,'networkBytes':uncompressed_bytes,
        'networkGzipSha256':digest(compressed),'networkGzipBytes':compressed.stat().st_size,
        'edgeCount':len(edges),'stronglyConnectedPassengerEdges':len(connected),
        'strongComponentShare':round(len(connected)/max(len(edges),1),4),
        'geographicBoundsWsen':bounds,'roadClassCounts':dict(sorted(types.items())),
        'speedKphCountsByClass':{k:dict(sorted(v.items())) for k,v in sorted(speeds.items())},
        'conversionLog':str(WORK/'expanded-netconvert.log'),
        'note':'Speed/lane values originate in OSM or SUMO type defaults; default tagging is preserved in the network for audit. No capacities or roads are manually inflated.'}
    out=ROOT/'research/diagnostics/expanded-network.json'
    out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__':main()
