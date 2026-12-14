"""Build replayable localized SUMO diagnostics from retained regional outputs.

Boundary vehicles are taken from the complete morning route file. Their local
arrival time is estimated by walking the original route with the retained
regional edge speeds. This preserves route turning sequences and approximates
regional arrival timing; it is a diagnostic replay, not a replacement for the
coupled full-region simulation.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "simulation/work"
OUT = WORK / "local-diagnostics"
NET = WORK / "expanded.net.xml.gz"
FULL_ROUTES = WORK / "expanded-am-0/routes.xml.gz"
STATS_JSON = ROOT / "data/processed/expanded-playback/am-0.json"
NET_META = json.loads((ROOT / "data/processed/expanded-network.json").read_text())
EDGE_IDS = json.loads(gzip.decompress((ROOT / "data/processed/diagnostics/expanded-edge-ids.json.gz").read_bytes()))
EDGE_INDEX = {edge: i for i, edge in enumerate(EDGE_IDS)}

# Bounds preserve several km of approaches, alternate streets and freeway
# connectors around the seven audited locations. Redwood City areas share a
# bounding region, but the same local run reports the two distinct locations.
AREAS = {
    "east-trimble": (-121.950, 37.360, -121.900, 37.415),
    "lakeshore": (-121.992, 37.368, -121.943, 37.425),
    "mountain-view": (-122.124, 37.394, -122.066, 37.451),
    "donohoe-us101": (-122.170, 37.414, -122.112, 37.511),
    "redwood-chestnut-main": (-122.247, 37.451, -122.192, 37.520),
    "lean-ramp": (-121.850, 37.235, -121.800, 37.265),
}
TARGETS = {
    "east-trimble": ["1424937048", "416196797#1", "416196796#0", "416196796#1", "933889695#0", "933889695#1", "933889695#1-AddedOffRampEdge"],
    "lakeshore": ["90446347#4"],
    "mountain-view": ["8927566", "394368089"],
    "donohoe-us101": ["-28617701", "8920470", "19852288", "395446379", "1054626559", "395446377", "395446377-AddedOffRampEdge"],
    "redwood-chestnut-main": ["396714870", "396714871", "1079304607", "394461205", "417324874#1", "-655290901#1", "655290901#1", "-573865587#0", "655290901#2"],
    "lean-ramp": ["-393691880#2", "-393691880#1", "-393691880#0", "393658327", "1100845985", "963585357-AddedOnRampEdge"],
}


def run(args, log):
    with log.open("w") as f:
        p = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(map(str,args))}; see {log}")


def top_level_children(stream):
    """Yield <net>'s direct children while leaving nested lane/state data intact."""
    depth = 0
    for event, element in ET.iterparse(stream, events=("start", "end")):
        if event == "start":
            depth += 1
            continue
        if depth == 2:
            yield element
            element.clear()
        depth -= 1


def local_edge_set(area: str, rebuild=False):
    folder = OUT / area
    folder.mkdir(parents=True, exist_ok=True)
    cut = folder / "selection.net.xml.gz"
    if rebuild:
        cut.unlink(missing_ok=True)
    if not cut.exists():
        west, south, east, north = AREAS[area]
        run([str(ROOT / ".venv/bin/netconvert"), "-s", str(NET), "--keep-edges.in-geo-boundary",
             f"{west},{south},{east},{north}", "--keep-edges.by-vclass", "passenger",
             "--remove-edges.isolated", "true", "--tls.join", "true", "-o", str(cut)], folder / "select.log")
    keep = set()
    with gzip.open(cut, "rb") as f:
        for _, e in ET.iterparse(f, events=("end",)):
            if e.tag == "edge" and e.get("function") != "internal":
                keep.add(e.get("id"))
            e.clear()
    if not keep:
        raise RuntimeError(f"No road edges in selected subnetwork {area}")
    return folder, keep


def filter_original_net(area: str, folder: Path, keep: set[str], fix_lane: bool = False):
    """Crop edge set from the original net XML without re-converting its geometry."""
    output = folder / ("corrected.net.xml.gz" if fix_lane else "replay.net.xml.gz")
    if output.exists():
        return output
    nodes, tls = set(), set()
    # First pass collects nodes and local signal controllers from retained roads.
    with gzip.open(NET, "rb") as f:
        for e in top_level_children(f):
            if e.tag == "edge" and e.get("id") in keep:
                nodes.update((e.get("from"), e.get("to")))
    # Read junction references in a second pass (they follow edge definitions).
    with gzip.open(NET, "rb") as f:
        for e in top_level_children(f):
            if e.tag == "junction" and e.get("id") in nodes and e.get("tl"):
                tls.add(e.get("tl"))
    internal = set()
    internal_lanes = set()
    with gzip.open(NET, "rb") as f:
        for e in top_level_children(f):
            if e.tag == "edge" and e.get("function") == "internal" and e.get("from") in nodes and e.get("to") in nodes:
                internal.add(e.get("id"))
                internal_lanes.update(lane.get("id") for lane in e.findall("lane"))
    edge_keep = keep | internal
    # Top-level XML is streamed; only the small selected subnetwork is retained.
    with gzip.open(NET, "rb") as source:
        events = ET.iterparse(source, events=("start", "end"))
        _, root = next(events)
        ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")
        root_open = ET.tostring(ET.Element("net", root.attrib), encoding="unicode")
        root_open = root_open[:-3] + ">" if root_open.endswith(" />") else root_open
        with gzip.open(output, "wt", compresslevel=6) as out:
            out.write(f'<?xml version="1.0" encoding="UTF-8"?>\n{root_open}\n')
            depth = 1
            for event, e in events:
                if event == "start":
                    depth += 1
                    continue
                if depth != 2:
                    depth -= 1
                    continue
                tag = e.tag
                include = False
                if tag == "location":
                    include = True
                elif tag == "edge":
                    include = e.get("id") in edge_keep
                    if include and fix_lane and e.get("id") == "1424937048":
                        lanes = e.findall("lane")
                        if len(lanes) != 6:
                            raise RuntimeError("East Trimble candidate lane count changed; refusing patch")
                        # OSM tags five motor lanes plus a bicycle lane; the
                        # converted sixth passenger lane is the confirmed mismatch.
                        lanes[5].set("allow", "bicycle")
                        lanes[5].attrib.pop("disallow", None)
                elif tag == "tlLogic":
                    include = e.get("id") in tls
                elif tag == "junction":
                    include = e.get("id") in nodes
                elif tag == "connection":
                    include = e.get("from") in edge_keep and e.get("to") in edge_keep and (not e.get("via") or e.get("via") in internal_lanes)
                elif tag == "roundabout":
                    listed = set((e.get("edges") or "").split())
                    include = bool(listed & keep)
                    if include:
                        e.set("edges", " ".join(sorted(listed & edge_keep)))
                elif tag in ("crossing", "walkingarea"):
                    include = e.get("node") in nodes
                if include:
                    out.write(ET.tostring(e, encoding="unicode") + "\n")
                e.clear()
                depth -= 1
            out.write("</net>\n")
    return output


def read_source_speeds():
    obj = json.loads(STATS_JSON.read_text())
    raw = gzip.decompress(base64.b64decode(obj["edgeData"]))
    blocks = []
    off = 0
    for _ in obj["times"]:
        count = struct.unpack_from("<I", raw, off)[0]
        off += 4
        by_idx = {}
        for edge, exposure, speed, entered, starts in struct.iter_unpack("<IIHII", memoryview(raw)[off:off + count * 18]):
            by_idx[edge] = speed
        off += count * 18
        blocks.append(by_idx)
    if off != len(raw):
        raise RuntimeError("Packed source edgeData length did not validate")
    return obj["times"], blocks


def speed_mps(edge_id: str, t: float, times, blocks):
    i = EDGE_INDEX.get(edge_id)
    if i is None:
        return 13.89
    edge = NET_META["edges"][i]
    default = max(4.0, edge[2] / 3.6)
    b = max(0, min(len(times)-1, int((t - times[0]) // 900)))
    value = blocks[b].get(i)
    return max(1.0, value * .1) if value else default


def local_runs(route: list[str], keep: set[str]):
    runs = []
    start = None
    for i, edge in enumerate(route + [""]):
        if i < len(route) and edge in keep:
            if start is None:
                start = i
        elif start is not None:
            runs.append((start, i, route[start:i]))
            start = None
    return runs


def departure_at(route: list[str], start: int, depart: float, times, blocks):
    t = depart
    for edge_id in route[:start]:
        i = EDGE_INDEX.get(edge_id)
        length = NET_META["edges"][i][3] if i is not None else 100.0
        remaining = max(length, 1.0)
        # Use the source time-bin speed and update bins if a long edge crosses
        # a boundary. This is an estimate of arrival at the local crop.
        while remaining > 0.01:
            b = max(0, min(len(times)-1, int((t - times[0]) // 900)))
            v = speed_mps(edge_id, t, times, blocks)
            dt = remaining / v
            if t < times[-1] and b < len(times)-1:
                boundary = times[0] + (b+1)*900
                step = min(dt, max(0.01, boundary - t))
            else:
                step = dt
            remaining -= step*v
            t += step
    return t


def future_rows_and_new_routes():
    """Recover exact paired origins from the retained, audited SUMO route manifest."""
    with gzip.open(ROOT / "data/processed/diagnostics/expanded-baseline-demand.json.gz", "rt") as f:
        base = json.load(f)["rows"]
    base_sorted = sorted(base, key=lambda r:r[0])
    with gzip.open(WORK / "expanded-am-reconciled-100/route-origins.json.gz", "rt") as f:
        future_origins = json.load(f)
    paired = json.loads((WORK / "expanded-am-reconciled-100/paired-route-audit.json").read_text())
    expected = json.loads((WORK / "expanded-am-reconciled-100/allocation.json").read_text())
    moved = paired["moved"]
    if len(base_sorted) != len(future_origins) or len(moved) != 391 or expected.get("units") != 3725:
        raise RuntimeError("Retained paired route audit does not describe the published 3,725-home case")
    if sum(row[1] == "work" for row in moved) != expected["changes"]["existingWorkersRelocated"] or sum(row[1] == "background" for row in moved) != expected["changes"]["existingNonworkTripsRelocated"]:
        raise RuntimeError("Paired route audit does not reconcile to retained housing allocation")
    return base_sorted, future_origins, moved


def missing_future_routes(changed: dict[int, tuple[str,str]], base_sorted, folder: Path):
    if not changed:
        return {}
    pairs = sorted(set(changed.values()))
    path = folder / "future-pairs.trips.xml.gz"
    with gzip.open(path, "wt") as f:
        f.write('<routes><vType id="car" vClass="passenger" speedFactor="normc(1,0.10,0.75,1.25)"/>\n')
        for i, (a,b) in enumerate(pairs):
            f.write(f'<trip id="p{i}" type="car" depart="0" from="{a}" to="{b}"/>\n')
        f.write('</routes>\n')
    out = folder / "future-pairs.rou.xml.gz"
    if not out.exists():
        run([str(ROOT/".venv/bin/duarouter"), "-n", str(NET), "-r", str(path), "-o", str(out),
             "--ignore-errors", "true", "--routing-algorithm", "dijkstra", "--routing-threads", "1", "--seed", "367"], folder/"future-routing.log")
    routes={}
    with gzip.open(out,"rb") as f:
        for _,e in ET.iterparse(f,events=("end",)):
            if e.tag=="vehicle":
                route=e.find("route")
                if route is not None:
                    route_edges=route.get("edges")
                    if route_edges:
                        i=int(e.get("id")[1:]); routes[pairs[i]]=route_edges.split()
                e.clear()
    return routes


def make_local_routes(area: str, variant: str, keep: set[str], folder: Path, changed, newroutes, speeds, seed: int):
    times, blocks = speeds
    area_file = folder / f"{area}-{variant}-s{seed}.rou.xml.gz"
    total_segments=0;by_start=Counter();max_depart=0;vehicles=[]
    with gzip.open(FULL_ROUTES,"rb") as source:
        for _,v in ET.iterparse(source,events=("end",)):
            if v.tag!="vehicle":
                continue
            idx=int(v.get("id")); departure=float(v.get("depart")); route=v.find("route").get("edges").split()
            if variant=="future" and idx in changed:
                pair=changed[idx]
                route=newroutes.get(pair)
                if route is None:
                    v.clear(); continue
            for seg_no,(lo,hi,part) in enumerate(local_runs(route,keep)):
                local_depart=departure_at(route,lo,departure,times,blocks)
                if local_depart>9900: continue
                vehicle=f'{variant}_{idx}_{seg_no}'
                vehicles.append((local_depart,vehicle," ".join(part)))
                by_start[part[0]]+=1;total_segments+=1;max_depart=max(max_depart,local_depart)
            v.clear()
    # SUMO requires departure-sorted route records. The original regional
    # route order is not preserved after estimated boundary arrival times.
    with gzip.open(area_file,"wt",compresslevel=6) as out:
        out.write('<routes><vType id="car" vClass="passenger" speedFactor="normc(1,0.10,0.75,1.25)"/>\n')
        for local_depart,vehicle,part in sorted(vehicles):
            out.write(f'<vehicle id="{vehicle}" type="car" depart="{local_depart:.2f}" departLane="best" departSpeed="max" departPos="random_free" arrivalPos="max"><route edges="{part}"/></vehicle>\n')
        out.write('</routes>\n')
    return area_file, {"routeSegments":total_segments,"boundaryEntryEdges":len(by_start),"entriesByEdge":by_start.most_common(20),"latestLocalArrival":round(max_depart,1)}


def patch_local_assumption(net_path: Path, area: str, variant: str, folder: Path):
    """One confirmed East Trimble passenger-lane correction, otherwise no edits."""
    if area=="east-trimble" and variant=="corrected":
        output=folder/"corrected.net.xml.gz"
        if output.exists(): return output
        with gzip.open(net_path,"rb") as source:
            tree=ET.parse(source)
        edge=next((e for e in tree.getroot().findall("edge") if e.get("id")=="1424937048"),None)
        if edge is None:
            raise RuntimeError("East Trimble lane correction target absent from local network")
        lanes=edge.findall("lane")
        if len(lanes)!=6:
            raise RuntimeError(f"Expected six converted lanes on East Trimble segment, found {len(lanes)}")
        lanes[5].set("allow","bicycle")
        lanes[5].attrib.pop("disallow",None)
        with gzip.open(output,"wb",compresslevel=6) as target:
            target.write(ET.tostring(tree.getroot(),encoding="utf-8",xml_declaration=True))
        return output
    return net_path


def run_sumo(area: str, scenario: str, seed: int, net: Path, route_file: Path, folder: Path):
    runid=f"{scenario}-tls0-s{seed}"
    add=folder/f"{runid}.add.xml"
    ET.ElementTree(ET.Element("additional",{})).write(add)
    # Whole local network edgeData are retained at 5-minute intervals, while
    # traffic volume/exposure comparisons are interpreted only at the target links.
    tree=ET.parse(add); root=tree.getroot()
    ET.SubElement(root,"edgeData",id="local",period="300",begin="1800",end="9000",file=str(folder/f"{runid}.edges.xml.gz"),excludeEmpty="true",withInternal="false")
    tree.write(add,encoding="utf-8",xml_declaration=True)
    args=[str(ROOT/".venv/bin/sumo"),"-n",str(net),"-r",str(route_file),"-a",str(add),
          "--begin","0","--end","9900","--seed",str(seed),"--no-step-log","true",
          "--time-to-teleport","600","--max-depart-delay","-1",
          "--mesosim","true","--meso-interpolate-pos","true","--meso-junction-control","true",
          "--meso-junction-control.limited","true","--meso-tls-penalty","0",
          "--summary-output",str(folder/f"{runid}.summary.xml"),"--summary-output.period","60",
          "--tripinfo-output",str(folder/f"{runid}.tripinfo.xml.gz"),"--tripinfo-output.write-unfinished","true"]
    started=time.monotonic()
    run(args,folder/f"{runid}.log")
    return {"elapsedSeconds":round(time.monotonic()-started,1),"summary":str(folder/f"{runid}.summary.xml"),"edgeData":str(folder/f"{runid}.edges.xml.gz")}


def save_index(results):
    index={"model":"localized boundary-replay; diagnostic only",
           "mesoTlsPenalty":0,"seedPolicy":"production seed plus paired local sensitivity seeds",
           "sourceRoutes":"simulation/work/expanded-am-0/routes.xml.gz",
           "sourceMeasurements":"data/processed/expanded-playback/am-0.json",
           "areas":results,
           "limitations":"External arrival times are estimated by walking retained routes using 15-minute regional edge mean speeds. Crop boundaries, isolated local route segments, mesoscopic junction behavior, full-network insertion failures and synthetic OSM-derived signals limit reproduction. These outputs are not merged into the regional model."}
    tmp=OUT/"run-index.json.tmp"
    tmp.write_text(json.dumps(index,indent=2)+"\n")
    tmp.replace(OUT/"run-index.json")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("areas",nargs="*",choices=sorted(AREAS),default=["east-trimble"])
    parser.add_argument("--seed",type=int,action="append",default=[])
    parser.add_argument("--rebuild",action="store_true")
    parser.add_argument("--keep-raw",action="store_true")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    base, future_origins, moved = future_rows_and_new_routes()
    moved_ids={row[0] for row in moved}
    changed={}
    # The retained route-origin vector was generated from the exact future
    # route file. Work and proxy non-work trips retain destination edges; only
    # their home-side origins are changed by the allocator.
    with gzip.open(FULL_ROUTES,"rb") as f:
        for _,v in ET.iterparse(f,events=("end",)):
            if v.tag=="vehicle":
                idx=int(v.get("id"))
                if idx in moved_ids:
                    old=v.find("route").get("edges").split()
                    if old[0] != future_origins[idx]:
                        changed[idx]=(future_origins[idx],old[-1])
                v.clear()
    if len(changed)!=len(moved):
        raise RuntimeError(f"Paired route origins do not reconcile: {len(changed)} changes vs {len(moved)} audited")
    speeds=read_source_speeds()
    routing_folder=OUT/"east-trimble"
    routing_folder.mkdir(parents=True,exist_ok=True)
    newroutes=missing_future_routes(changed,base,routing_folder)
    if len(newroutes)!=len(set(changed.values())):
        raise RuntimeError(f"Unrouted housing-adjusted OD pairs: got {len(newroutes)} of {len(set(changed.values()))}")
    print(f"baselineRows={len(base)} fixedPopulationRows={len(future_origins)} changedODRows={len(changed)}",flush=True)
    index_path=OUT/"run-index.json"
    results=json.loads(index_path.read_text()).get("areas",[]) if index_path.exists() else []
    seeds=args.seed or [367]
    for area in args.areas:
        folder, keep=local_edge_set(area,args.rebuild)
        # Preserve exact original converted geometry, lane connections and signal programs.
        localnet=folder/"selection.net.xml.gz"
        print(f"{area}: edges={len(keep)} net={localnet.stat().st_size} bytes",flush=True)
        for variant in ("baseline","future"):
            routedata,route_summary=make_local_routes(area,variant,keep,folder,changed,newroutes,speeds,367)
            for seed in seeds:
                for net_variant in (["baseline","corrected"] if area=="east-trimble" else ["baseline"]):
                    chosen=patch_local_assumption(localnet,area,net_variant,folder)
                    runid=f"{variant}-{net_variant}-tls0-s{seed}"
                    simdir=folder/f"{runid}.summary.xml"
                    edgefile=folder/f"{runid}.edges.xml.gz"
                    prior=next((r for r in results if (r.get("area"),r.get("variant"),r.get("networkVariant"),r.get("seed"))==(area,variant,net_variant,seed)),None)
                    if not (simdir.exists() and edgefile.exists()):
                        sim=run_sumo(area,f"{variant}-{net_variant}",seed,chosen,routedata,folder)
                        results.append({"area":area,"variant":variant,"networkVariant":net_variant,"seed":seed,
                                        "networkEdges":len(keep),"routeData":route_summary,"mesoTlsPenalty":0,**sim})
                        print(f"completed {area} {variant}/{net_variant} seed={seed} elapsed={sim['elapsedSeconds']}s",flush=True)
                        save_index(results)
                    else:
                        print(f"retained {area} {variant}/{net_variant} seed={seed}",flush=True)
                        if not prior:
                            results.append({"area":area,"variant":variant,"networkVariant":net_variant,"seed":seed,
                                            "networkEdges":len(keep),"routeData":route_summary,"elapsedSeconds":None,
                                            "summary":str(simdir),"edgeData":str(edgefile),"mesoTlsPenalty":0})
                            save_index(results)
        if not args.keep_raw:
            # Keep the source routes, processed local measurements, selected
            # network, summaries and logs. Recreate bulky local trip/route XML
            # from the retained source route artifacts when resuming.
            for path in folder.glob("*-s*.rou.xml.gz"):
                path.unlink(missing_ok=True)
            for path in folder.glob("*.tripinfo.xml.gz"):
                path.unlink(missing_ok=True)
        # Keep local network, route fixture, source logs and summaries for resumability;
        # large SUMO files can be pruned only after results are summarized.
    (OUT/"run-index.json").write_text(json.dumps({"model":"localized boundary-replay; diagnostic only","sourceRoutes":"simulation/work/expanded-am-0/routes.xml.gz","sourceMeasurements":"data/processed/expanded-playback/am-0.json","areas":results,"limitations":"External arrival times are estimated from retained 15-minute edge mean speeds. Crop boundaries, mesoscopic junctions, full-network insertion failures and static OSM-derived signals limit reproduction; outputs are not merged into the regional model."},indent=2)+"\n")


if __name__=="__main__":
    main()
