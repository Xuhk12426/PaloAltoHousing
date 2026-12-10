"""Build one file for file:// use from reviewed and simulated inputs."""
import argparse
import base64
import gzip
import json
from pathlib import Path
import re
import struct

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'
DATA=ROOT/'data/processed'

def read(path):return json.loads(path.read_text())

def pack_network(network):
    data=bytearray()
    for name,cls,speed,length,coords in network.pop('edges'):
        data.extend(struct.pack('<HBBHH',name,cls,speed,length,len(coords)))
        data.extend(struct.pack(f'<{len(coords)}H',*coords))
    network['packedEdges']=base64.b64encode(data).decode('ascii')
    return network

def thin_playback(run):
    """Keep four of every five sampled vehicle IDs. Edge and trip data are unchanged."""
    data=gzip.decompress(base64.b64decode(run['fcd']))
    out=bytearray()
    offset=0
    for _ in range(run['frames']):
        size=struct.unpack_from('<H',data,offset)[0]
        offset+=2
        retained=bytearray()
        for row in struct.iter_unpack('<HHH',data[offset:offset+size*6]):
            if row[0]%5!=4:
                retained.extend(struct.pack('<HHH',*row))
        out.extend(struct.pack('<H',len(retained)//6))
        out.extend(retained)
        offset+=size*6
    run['fcd']=base64.b64encode(gzip.compress(out,compresslevel=6,mtime=0)).decode('ascii')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--matched-gateways',action='store_true')
    args=parser.parse_args()
    release=read(ROOT/'simulation/release.json')
    scenario_dir=DATA/('matched' if args.matched_gateways else release['scenarioDirectory'])
    c=read(DATA/'commutes.json')
    scenarios=[read(path) for path in sorted(scenario_dir.glob('*.json')) if re.fullmatch(r'(am|pm)-\d+\.json',path.name)]
    ids={run['id'] for run in scenarios}
    if not {'pm-0','pm-100'}.issubset(ids):
        scenarios=[run for run in scenarios if not run['id'].startswith('pm-')]
    visual_share=.8 if len(scenarios)>5 else 1
    if visual_share<1:
        for run in scenarios:thin_playback(run)
    payload={
        'network':pack_network(read(DATA/'network.json')),'housing':read(DATA/'housing.json'),
        'context':read(DATA/'context.json'),'commuting':{'groups':c['groups'],'zoneCount':len(c['zones']),'homeCounties':c['homeCounties']},
        'config':read(ROOT/'simulation/config.json'),'sources':read(ROOT/'research/sources.json'),
        'scenarios':scenarios,'visualShare':visual_share,'corridors':read(ROOT/'research/corridors.json'),
    }
    page=(WEB/'index.html').read_text()
    for label,file in [('STYLES','styles.css'),('MAP','map.js'),('APP','app.js')]:
        asset=(WEB/file).read_text()
        if label=='APP':asset+='\n'+(WEB/'method.js').read_text()
        page=page.replace(f'/* {label} */',asset)
    page=page.replace('/* PAYLOAD */',json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
    output=ROOT/'dist/PaloAltoHousing.html'
    output.parent.mkdir(exist_ok=True)
    output.write_text(page,encoding='utf-8')
    print(output,output.stat().st_size,'bytes',len(scenarios),'SUMO scenarios')

if __name__=='__main__':main()
