"""Aggregate matched two-direction SUMO corridor sections from full edge data."""
import base64,gzip,json,struct
from pathlib import Path
from acquire_data import ROOT

PROCESSED=ROOT/'data/processed'
def aggregate(run,corridors,edge_count):
    data=gzip.decompress(base64.b64decode(run['edgeData']));version=run.get('edgeFormatVersion',1)
    width=18 if version==3 else 16 if version==2 else 10
    fmt='<IIHII' if version==3 else '<HIHII' if version==2 else '<HHHHH';offset=0
    wanted=[set(c['edges']) for c in corridors];totals=[{'time':0,'meters':0,'entries':0} for _ in corridors]
    for _ in run['times']:
        count=struct.unpack_from('<I' if version==3 else '<H',data,offset)[0]
        offset+=4 if version==3 else 2
        for _ in range(count):
            edge,seconds,speed,entered,departed=struct.unpack_from(fmt,data,offset);offset+=width
            assert edge<edge_count
            for i,ids in enumerate(wanted):
                if edge in ids:
                    totals[i]['time']+=seconds
                    totals[i]['meters']+=seconds*speed/36
                    totals[i]['entries']+=entered+departed
    assert offset==len(data)
    return [{'mph':round(t['meters']/t['time']*2.236936,2) if t['time'] else None,
             'entries':t['entries'] if c['edges'] else None} for c,t in zip(corridors,totals)]
def main():
    network=json.loads((PROCESSED/'network.json').read_text());corridors=json.loads((ROOT/'research/corridors.json').read_text())
    for c in corridors:
        assert c['edges'],c['label']
        assert all(network['names'][network['edges'][i][0]]==c['route'] for i in c['edges']),c
    dirs=[PROCESSED/'matched']
    if (PROCESSED/'high-fidelity').exists():dirs.append(PROCESSED/'high-fidelity')
    count=0
    for directory in dirs:
        for path in sorted(directory.glob('*.json')):
            try:run=json.loads(path.read_text())
            except (ValueError,OSError):continue
            if not run.get('id','').startswith(('am-','pm-')) or not run.get('edgeData'):continue
            run['corridors']=aggregate(run,corridors,len(network['edges']))
            temp=path.with_suffix('.corridors.tmp');temp.write_text(json.dumps(run,separators=(',',':')));temp.replace(path);count+=1
    print(f'Updated corridor metrics in {count} scenario records.')
if __name__=='__main__':main()
