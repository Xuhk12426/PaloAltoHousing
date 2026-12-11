"""Snapshot completed SQLite route batches without interrupting SUMO."""
import argparse,gzip,hashlib,json,os,sqlite3,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('cache',type=Path);p.add_argument('out',type=Path);p.add_argument('--watch',action='store_true');p.add_argument('--interval',type=int,default=30);a=p.parse_args();last=-1
while True:
 db=sqlite3.connect('file:'+str(a.cache)+'?mode=ro',uri=True)
 count,fail=db.execute('select count(*),sum(route is null) from routes').fetchone();fail=fail or 0
 if count!=last:
  a.out.parent.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=a.out.parent) as d:
   snapshot=Path(d)/'routes.sqlite3';dest=sqlite3.connect(snapshot);db.backup(dest)
   count,fail=dest.execute('select count(*),sum(route is null) from routes').fetchone();fail=fail or 0
   dest.close()
   tmp=a.out.with_suffix(a.out.suffix+'.tmp')
   with snapshot.open('rb') as src,tmp.open('wb') as raw:
    with gzip.GzipFile(fileobj=raw,mode='wb',compresslevel=6,mtime=0) as out:
     while block:=src.read(1024*1024):out.write(block)
   os.replace(tmp,a.out)
  with a.out.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
  info={'routes':count,'failedQueries':fail,'sha256':digest,'cache':str(a.cache),'timestampUTC':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
  a.out.with_suffix(a.out.suffix+'.json').write_text(json.dumps(info,indent=2)+'\n')
  print(json.dumps(info),flush=True);last=count
 db.close()
 if not a.watch:break
 time.sleep(a.interval)
