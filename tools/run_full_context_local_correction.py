"""Run matched full-context SUMO diagnostics only for audited local links.

The existing production routes are reused. The sole network change is the
confirmed East Trimble sixth passenger lane, which OSM tags as a cycle lane.
The output records targeted edges only and disables FCD. These diagnostics are
not a production replacement; they test whether the local network correction
changes the reported links in their original regional traffic context.
"""
from __future__ import annotations
import gzip
import json
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/"simulation/work"
DIAG=WORK/"local-diagnostics"
NET=WORK/"expanded.net.xml.gz"
BASE_ROUTES=WORK/"expanded-am-0/routes.xml.gz"
FUTURE_ORIGINS=WORK/"expanded-am-reconciled-100/route-origins.json.gz"
PAIR_AUDIT=WORK/"expanded-am-reconciled-100/paired-route-audit.json"
PAIR_INPUT=DIAG/"future-pairs.trips.xml.gz"
PAIR_ROUTES=DIAG/"future-pairs.rou.xml.gz"
FULL_NET=Path("/dev/shm/paloalto-expanded-east-trimble-lane-corrected.net.xml.gz")
FULL_FUTURE=Path("/dev/shm/paloalto-expanded-am-reconciled-100.rou.xml.gz")


def run(args,log):
    with log.open("w") as f:
        p=subprocess.run(args,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}); see {log}")


def top_children(events,root_already_seen=False):
    depth=1 if root_already_seen else 0
    for event,e in events:
        if event=="start":
            depth+=1;continue
        if depth==2:
            yield e
            e.clear()
        depth-=1


def build_corrected_network():
    if FULL_NET.exists():
        return
    with gzip.open(NET,"rb") as src:
        it=ET.iterparse(src,events=("start","end"));_,root=next(it)
        ET.register_namespace("xsi","http://www.w3.org/2001/XMLSchema-instance")
        root_open=ET.tostring(ET.Element("net",root.attrib),encoding="unicode")
        root_open=root_open[:-3]+">" if root_open.endswith(" />") else root_open
        patched=0
        with gzip.open(FULL_NET,"wt",compresslevel=6) as out:
            out.write('<?xml version="1.0" encoding="UTF-8"?>\n'+root_open+'\n')
            for e in top_children(it,root_already_seen=True):
                if e.tag=="edge" and e.get("id")=="1424937048":
                    lanes=e.findall("lane")
                    if len(lanes)!=6:
                        raise RuntimeError(f"Expected 6 converted lanes on East Trimble, found {len(lanes)}")
                    lanes[5].set("allow","bicycle")
                    lanes[5].attrib.pop("disallow",None)
                    patched+=1
                out.write(ET.tostring(e,encoding="unicode")+'\n')
            out.write('</net>\n')
    if patched!=1:
        FULL_NET.unlink(missing_ok=True)
        raise RuntimeError(f"Expected one target lane patch, performed {patched}")
    print(f"Patched full network candidate: {FULL_NET} ({FULL_NET.stat().st_size:,} compressed bytes)",flush=True)


def read_pair_routes():
    origins=json.load(gzip.open(FUTURE_ORIGINS,"rt"))
    moved=json.load(open(PAIR_AUDIT))["moved"]
    moved_ids={int(row[0]) for row in moved}
    pairs=set()
    with gzip.open(BASE_ROUTES,"rb") as f:
        for _,v in ET.iterparse(f,events=("end",)):
            if v.tag!="vehicle":continue
            ident=int(v.get("id"))
            if ident in moved_ids:
                route=v.find("route"); edges=route.get("edges").split() if route is not None else []
                if not edges or ident>=len(origins):
                    raise RuntimeError(f"Missing retained route or future origin for relocated trip {ident}")
                pairs.add((origins[ident],edges[-1]))
            v.clear()
    input_pairs=sorted(pairs)
    if len(input_pairs)!=340:
        raise RuntimeError(f"Expected 340 unique moved OD pairs, found {len(input_pairs)}")
    if not PAIR_ROUTES.exists():
        with gzip.open(PAIR_INPUT,"wt",compresslevel=6) as f:
            f.write('<routes><vType id="car" vClass="passenger" speedFactor="normc(1,0.10,0.75,1.25)"/>\n')
            for i,(origin,destination) in enumerate(input_pairs):
                f.write(f'<trip id="p{i}" type="car" depart="0" from="{origin}" to="{destination}"/>\n')
            f.write('</routes>\n')
        run([str(ROOT/".venv/bin/duarouter"),"-n",str(NET),"-r",str(PAIR_INPUT),"-o",str(PAIR_ROUTES),
             "--ignore-errors","true","--routing-algorithm","dijkstra","--routing-threads","1","--seed","367"],
            DIAG/"future-pair-routing.log")
    routes={}
    with gzip.open(PAIR_ROUTES,"rb") as f:
        for _,e in ET.iterparse(f,events=("end",)):
            if e.tag=="vehicle":
                r=e.find("route")
                if r is not None and r.get("edges"):
                    routes[input_pairs[int(e.get("id")[1:])]]=r.get("edges")
                e.clear()
    if len(routes)!=len(input_pairs):
        raise RuntimeError(f"Housing route cache mismatch: {len(routes)} routes for {len(input_pairs)} pairs")
    return routes


def build_future_routes():
    if FULL_FUTURE.exists():return
    origins=json.load(gzip.open(FUTURE_ORIGINS,"rt"))
    moved=json.load(open(PAIR_AUDIT))["moved"]
    moved_ids={int(row[0]) for row in moved}
    pair_routes=read_pair_routes()
    changed=0;vehicles=0
    with gzip.open(BASE_ROUTES,"rb") as src, gzip.open(FULL_FUTURE,"wt",compresslevel=6) as out:
        out.write('<routes><vType id="car" vClass="passenger" speedFactor="normc(1,0.10,0.75,1.25)"/>\n')
        for _,v in ET.iterparse(src,events=("end",)):
            if v.tag!="vehicle":continue
            ident=int(v.get("id"));route=v.find("route")
            if ident in moved_ids:
                old=route.get("edges").split();pair=(origins[ident],old[-1])
                replacement=pair_routes.get(pair)
                if replacement is None:
                    raise RuntimeError(f"Unrouted relocated OD pair for vehicle {ident}: {pair}")
                route.set("edges",replacement);changed+=1
            out.write(ET.tostring(v,encoding="unicode")+'\n')
            vehicles+=1;v.clear()
        out.write('</routes>\n')
    if vehicles!=177811 or changed!=len(moved):
        FULL_FUTURE.unlink(missing_ok=True)
        raise RuntimeError(f"Future route accounting mismatch: {vehicles} vehicles, {changed} changes")
    print(f"Built paired future route file: scheduled={vehicles}; relocated route origins={changed}",flush=True)


def targeted_edges():
    audit=json.load(open(ROOT/"research/diagnostics/reported-road-change-audit.json"))
    meta=json.load(open(ROOT/"data/processed/expanded-network.json"))
    ids=json.load(gzip.open(ROOT/"data/processed/diagnostics/expanded-edge-ids.json.gz","rt"))
    selected=set()
    for label,case in audit["cases"].items():
        i=case["edgeIndex"];selected.add(ids[i])
        for direction in ("incoming","outgoing"):
            for item in audit["passengerLaneAdjacency"][label][direction]:
                selected.add(ids[item["edgeIndex"]])
    return sorted(selected)


def main():
    build_corrected_network();build_future_routes()
    edges=targeted_edges();results=[]
    add=DIAG/"full-context.add.xml"
    root=ET.Element("additional")
    ET.SubElement(root,"edgeData",id="reported-local-sites",period="300",begin="1800",end="9000",
                  edges=" ".join(edges),excludeEmpty="true",withInternal="false",file="/dev/null")
    # A run-specific output filename is substituted per run below.
    tree=ET.ElementTree(root)
    for seed in (367,368):
        for scenario,routefile in (("baseline",BASE_ROUTES),("future-3725",FULL_FUTURE)):
            runid=f"{scenario}-corrected-lane-s{seed}"
            edgefile=(DIAG/f"{runid}.edges.xml.gz").resolve()
            root.find("edgeData").set("file",str(edgefile))
            tree.write(add,encoding="utf-8",xml_declaration=True)
            summary=(DIAG/f"{runid}.summary.xml").resolve()
            started=time.monotonic()
            command=[str(ROOT/".venv/bin/sumo"),"-n",str(FULL_NET),"-r",str(routefile),"-a",str(add),
                     "--begin","0","--end","9900","--seed",str(seed),"--no-step-log","true",
                     "--time-to-teleport","600","--max-depart-delay","-1","--mesosim","true",
                     "--meso-interpolate-pos","true","--meso-junction-control","true",
                     "--meso-junction-control.limited","true","--meso-tls-penalty","0",
                     "--summary-output",str(summary),"--summary-output.period","60"]
            run(command,DIAG/f"{runid}.log")
            result={"scenario":scenario,"seed":seed,"elapsedSeconds":round(time.monotonic()-started,1),
                    "networkChange":"East Trimble OSM cycleway fifth lane permission only",
                    "summary":str(summary.relative_to(ROOT)),"edgeData":str(edgefile.relative_to(ROOT)),
                    "scheduledTrips":177811}
            results.append(result)
            checkpoint=DIAG/"full-context-run-index.json"
            checkpoint.write_text(json.dumps({"tlsPenalty":0,"sampleProbability":0,"edgeListCount":len(edges),
                    "scenarioRouteMethod":"retained baseline routes plus 340 Dijkstra-routed changed OD pairs",
                    "results":results,"note":"Full regional network context, targeted measurements only. Candidate correction diagnostics, not production results."},indent=2)+"\n")
            print(f"completed full-context {scenario} seed={seed} in {result['elapsedSeconds']}s",flush=True)


if __name__=="__main__":main()
