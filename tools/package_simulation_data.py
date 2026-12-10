"""Package full SUMO frame captures into reproducible, versioned time chunks."""
import argparse,base64,gzip,json,struct,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/processed';OUT=BASE/'playback';CHUNK_FRAMES=60
def package(source):
    runs=[]
    for p in sorted(source.glob('*.json')):
        if not p.stem.startswith(('am-','pm-')):continue
        run=json.loads(p.read_text());version=run.get('formatVersion',1);raw=gzip.decompress(base64.b64decode(run['fcd']));off=0;frames=[]
        for _ in range(run['frames']):
            start=off;count=struct.unpack_from('<I' if version==2 else '<H',raw,off)[0];off+=4 if version==2 else 2;width=8 if version==2 else 6;off+=count*width
            if off>len(raw):raise ValueError(f'{p}: truncated FCD frame')
            frames.append(raw[start:off])
        if off!=len(raw):raise ValueError(f'{p}: trailing FCD bytes')
        sid=run['id'];folder=OUT/'fcd'/sid
        if folder.exists():shutil.rmtree(folder)
        folder.mkdir(parents=True,exist_ok=True);chunks=[]
        for first in range(0,len(frames),CHUNK_FRAMES):
            name=f'{first//CHUNK_FRAMES:04}.bin.gz';(folder/name).write_bytes(gzip.compress(b''.join(frames[first:first+CHUNK_FRAMES]),compresslevel=6,mtime=0))
            chunks.append({'path':f'fcd/{sid}/{name}','first':first,'count':len(frames[first:first+CHUNK_FRAMES])})
        summary={k:v for k,v in run.items() if k!='fcd'};summary.update({'formatVersion':version,'edgeFormatVersion':run.get('edgeFormatVersion',1),'fcdChunks':chunks,'chunkFrameCount':CHUNK_FRAMES})
        (OUT/f'{sid}.json').write_text(json.dumps(summary,separators=(',',':')))
        runs.append({'id':sid,'frameCount':len(frames),'chunks':len(chunks),'captureProbability':summary.get('captureProbability',.025),'interval':summary['stride']})
    manifest={'formatVersion':1,'scenarios':runs}
    return runs
def main():
    p=argparse.ArgumentParser();p.add_argument('--all',action='store_true');args=p.parse_args()
    if OUT.exists():shutil.rmtree(OUT)
    OUT.mkdir(parents=True,exist_ok=True)
    sources=[BASE/'matched',BASE/'high-fidelity'] if args.all else [BASE/'high-fidelity']
    all_runs={}
    for source in sources:all_runs.update({s['id']:s for s in package(source)})
    manifest={'formatVersion':1,'scenarios':sorted(all_runs.values(),key=lambda s:s['id'])}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'scenarios':len(all_runs),'chunkBytes':sum(x.stat().st_size for x in (OUT/'fcd').rglob('*') if x.is_file()),'summaryBytes':sum(x.stat().st_size for x in OUT.glob('*.json')),'manifest':manifest},indent=2))
if __name__=='__main__':main()
