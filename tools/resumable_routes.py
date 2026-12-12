"""Resumable passenger OD routing, keyed by network and routing configuration."""
import hashlib,json,sqlite3,subprocess,time,xml.etree.ElementTree as ET
from pathlib import Path


def route_pairs(path, net, rows, seed, batch_size=10000):
    net=Path(net)
    with net.open('rb') as f: network_hash=hashlib.file_digest(f,'sha256').hexdigest()
    version=subprocess.check_output(['duarouter','--version'],text=True).splitlines()[0]
    config={'network':network_hash,'algorithm':'dijkstra','vehicle':'passenger','seed':seed,'sumo':version,'threads':1}
    fingerprint=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
    cache=path.parent/'route-cache'/fingerprint
    cache.mkdir(parents=True,exist_ok=True)
    (cache/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    db=sqlite3.connect(cache/'routes.sqlite3')
    db.execute('CREATE TABLE IF NOT EXISTS routes (origin TEXT, destination TEXT, route TEXT, PRIMARY KEY(origin,destination)) WITHOUT ROWID')
    keys=sorted({(r[1],r[2]) for r in rows})
    missing=[(a,b) for a,b in keys if db.execute('SELECT 1 FROM routes WHERE origin=? AND destination=?',(a,b)).fetchone() is None]
    print('Route cache',fingerprint[:12], 'unique',len(keys),'cached',len(keys)-len(missing),'remaining',len(missing),flush=True)
    # Queries use the same vehicle type and zero departure time. SUMO can
    # reuse the exact Dijkstra search frontier across destinations at one origin.
    for start in range(0,len(missing),batch_size):
        batch=missing[start:start+batch_size]
        root=ET.Element('routes');ET.SubElement(root,'vType',id='car',vClass='passenger')
        ids={hashlib.sha256(json.dumps([a,b],separators=(',',':')).encode()).hexdigest():i for i,(a,b) in enumerate(batch)}
        for ident,i in ids.items():
            a,b=batch[i]
            ET.SubElement(root,'trip',id=ident,depart='0',type='car',**{'from':a,'to':b})
        inp=cache/'batch.trips.xml';out=cache/'batch.routes.xml';log=cache/'batch.log'
        ET.ElementTree(root).write(inp); del root
        started=time.monotonic()
        with log.open('w') as f:
            proc=subprocess.Popen(['duarouter','-n',str(net),'-r',str(inp),'-o',str(out),'--ignore-errors','true','--routing-algorithm','dijkstra','--seed',str(seed),'--routing-threads','1','--bulk-routing','true','--no-step-log','true'],stdout=f,stderr=subprocess.STDOUT)
            while proc.poll() is None:
                try:
                    memory=Path('/sys/fs/cgroup/memory.current').read_text().strip()
                except OSError:memory='unavailable'
                try:
                    children=Path(f'/proc/{proc.pid}/task/{proc.pid}/children').read_text().split()
                    actual_pid=children[0] if children else proc.pid
                    rss=next(x.split(':',1)[1].strip() for x in Path(f'/proc/{actual_pid}/status').read_text().splitlines() if x.startswith('VmRSS:'))
                except (OSError,StopIteration):rss='unavailable'
                print('routing',start,'/',len(missing),'elapsed',round(time.monotonic()-started),'s router RSS',rss,'cgroup bytes',memory,flush=True)
                try:proc.wait(timeout=30)
                except subprocess.TimeoutExpired:pass
            if proc.returncode:raise subprocess.CalledProcessError(proc.returncode,proc.args)
        found={}
        for _,v in ET.iterparse(out,events=('end',)):
            if v.tag=='vehicle':
                n=ids[v.get('id')]; route=v.find('route')
                if route is not None:
                    edges=route.get('edges'); parts=edges.split()
                    if (parts[0],parts[-1]) != batch[n]:raise ValueError('route endpoints differ from query')
                    found[n]=edges
                v.clear()
        with db:
            db.executemany('INSERT OR REPLACE INTO routes VALUES (?,?,?)',((a,b,found.get(i)) for i,(a,b) in enumerate(batch)))
        for f in (inp,out,out.with_name('batch.routes.alt.xml')): f.unlink(missing_ok=True)
        print('Route batch',start+len(batch),'/',len(missing),'routed',len(found),'failed',len(batch)-len(found),'seconds',round(time.monotonic()-started,1),flush=True)
    target=path/'routes.xml';tmp=path/'routes.xml.tmp';failures=0;failed_rows=[]
    with tmp.open('w') as f:
        f.write('<routes>\n<vType id="car" vClass="passenger" speedFactor="normc(1,0.10,0.75,1.25)"/>\n')
        for i,(t,a,b,*_) in enumerate(rows):
            route=db.execute('SELECT route FROM routes WHERE origin=? AND destination=?',(a,b)).fetchone()[0]
            if route is None:
                failures+=1
                failed_rows.append({'id':i,'departure':t,'origin':a,'destination':b})
                continue
            f.write(f'<vehicle id="{i}" type="car" depart="{t}" departLane="best" departSpeed="max" departPos="random_free" arrivalPos="max"><route edges="{route}"/></vehicle>\n')
        f.write('</routes>\n')
    tmp.replace(target)
    (path/'routing-accounting.json').write_text(json.dumps({'fingerprint':fingerprint,'scheduled':len(rows),'routed':len(rows)-failures,'routingFailures':failures,'uniqueQueries':len(keys)},indent=2)+'\n')
    (path/'routing-failures.json').write_text(json.dumps(failed_rows,separators=(',',':'))+'\n')
    db.close()
    print('Demand route accounting',len(rows),'scheduled,',failures,'failed',flush=True)
