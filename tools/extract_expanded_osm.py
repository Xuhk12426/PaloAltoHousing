"""Filter a dated Geofabrik PBF into a relation-aware South Bay road input.

The extract includes regional arterials/freeways in the expanded coverage and
residential-class roads in selected connected municipal cores. It retains whole
OSM ways intersecting those areas so ramps and junction approaches are not cut
at a clipping line. OSM nodes, original tags, traffic-control nodes and complete
turn-restriction relations are preserved. No geometry or lane is invented.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import hashlib
import xml.etree.ElementTree as ET

import osmium

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / 'data/cache/norcal-261210.osm.pbf'
DEFAULT_OUTPUT = ROOT / 'simulation/work/expanded/region-expanded.osm'

# This is an expanded connected road-coverage envelope, not the display extent.
# It reaches the connected approaches to SR 84/92 north, I-880/I-680 east,
# CA 85/CA 87 south, and I-280/US 101 west. All important corridors overlap
# the old region by at least 5 km before they meet the new model boundary.
EXTENT = (-122.40, 37.17, -121.72, 37.64)
REGIONAL_CLASSES = {
    'motorway', 'trunk', 'primary', 'secondary', 'tertiary',
    'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link',
}
LOCAL_CLASSES = {'residential', 'unclassified', 'living_street'}
# Municipal detail areas connect arterial alternatives around high-demand
# communities while avoiding a full microscopic street inventory of the Bay.
LOCAL_DETAIL = (
    (-122.29, 37.40, -122.09, 37.60),  # Redwood City, Menlo Park, East Palo Alto, Palo Alto
    (-122.14, 37.34, -122.00, 37.48),  # Mountain View and Sunnyvale
    (-122.02, 37.31, -121.86, 37.47),  # Santa Clara, San Jose north, Milpitas
    (-121.97, 37.16, -121.80, 37.32),  # San Jose / CA 85 and CA 87 approaches
    (-122.08, 37.50, -121.87, 37.64),  # Newark, Fremont and I-880 approaches
)


def in_box(lon: float, lat: float, box: tuple[float, float, float, float]) -> bool:
    return box[0] <= lon <= box[2] and box[1] <= lat <= box[3]


def near_selection(lon: float, lat: float, cls: str) -> bool:
    if not in_box(lon, lat, EXTENT):
        return False
    if cls in REGIONAL_CLASSES:
        return True
    return cls in LOCAL_CLASSES and any(in_box(lon, lat, b) for b in LOCAL_DETAIL)


class RoadExtract(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.ways: dict[int, tuple[list[int], dict[str, str]]] = {}
        self.nodes: dict[int, tuple[float, float]] = {}
        self.controls: dict[int, dict[str, str]] = {}
        self.relations: list[tuple[int, list[tuple[str, int, str]], dict[str, str]]] = []
        self.restrictions_seen = 0
        self.restrictions_incomplete = 0
        self.class_counts: dict[str, int] = {}

    def node(self, node: osmium.osm.Node) -> None:
        if node.location.valid() and node.tags.get('highway') in {'traffic_signals', 'stop', 'give_way', 'crossing'}:
            if in_box(node.location.lon, node.location.lat, EXTENT):
                self.controls[node.id] = dict(node.tags)

    def way(self, way: osmium.osm.Way) -> None:
        cls = way.tags.get('highway', '')
        if cls not in REGIONAL_CLASSES | LOCAL_CLASSES:
            return
        points = [(n.ref, n.lon, n.lat) for n in way.nodes if n.location.valid()]
        if len(points) != len(way.nodes) or not any(near_selection(lon, lat, cls) for _, lon, lat in points):
            return
        self.ways[way.id] = ([ref for ref, _, _ in points], dict(way.tags))
        self.nodes.update({ref: (lon, lat) for ref, lon, lat in points})
        self.class_counts[cls] = self.class_counts.get(cls, 0) + 1

    def relation(self, relation: osmium.osm.Relation) -> None:
        if relation.tags.get('type') != 'restriction':
            return
        self.restrictions_seen += 1
        members = [(m.type, m.ref, m.role) for m in relation.members]
        if all((ref in self.ways if kind == 'w' else ref in self.nodes if kind == 'n' else False)
               for kind, ref, _ in members):
            self.relations.append((relation.id, members, dict(relation.tags)))
        else:
            self.restrictions_incomplete += 1


def write_osm(data: RoadExtract, path: Path) -> None:
    root = ET.Element('osm', version='0.6', generator='Palo Alto Housing Atlas / OSM')
    for node_id, (lon, lat) in sorted(data.nodes.items()):
        node = ET.SubElement(root, 'node', id=str(node_id), lon=f'{lon:.7f}', lat=f'{lat:.7f}')
        for k, v in data.controls.get(node_id, {}).items():
            ET.SubElement(node, 'tag', k=k, v=v)
    for way_id, (refs, tags) in sorted(data.ways.items()):
        way = ET.SubElement(root, 'way', id=str(way_id))
        for ref in refs:
            ET.SubElement(way, 'nd', ref=str(ref))
        for k, v in sorted(tags.items()):
            ET.SubElement(way, 'tag', k=k, v=v)
    for relation_id, members, tags in data.relations:
        relation = ET.SubElement(root, 'relation', id=str(relation_id))
        for kind, ref, role in members:
            ET.SubElement(relation, 'member', type={'w': 'way', 'n': 'node', 'r': 'relation'}[kind],
                          ref=str(ref), role=role)
        for k, v in sorted(tags.items()):
            ET.SubElement(relation, 'tag', k=k, v=v)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    ap.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = ap.parse_args()
    if not args.source.exists():
        raise SystemExit(f'Missing PBF {args.source}; download source in research/dataset_manifest.json')
    data = RoadExtract()
    data.apply_file(str(args.source), locations=True)
    write_osm(data, args.output)
    with args.source.open('rb') as source_handle:
        digest = hashlib.file_digest(source_handle, 'sha256').hexdigest()
    report = {
        'source': str(args.source.relative_to(ROOT)) if args.source.is_relative_to(ROOT) else str(args.source),
        'sourceSha256': digest,
        'extentWestSouthEastNorth': EXTENT,
        'roadWayCountsByOSMClass': dict(sorted(data.class_counts.items())),
        'selectedWays': len(data.ways),
        'selectedRoadNodes': len(data.nodes),
        'trafficControlNodesRetained': sum(n in data.nodes for n in data.controls),
        'restrictionRelations': data.restrictions_seen,
        'completeRestrictionRelations': len(data.relations),
        'incompleteRestrictionRelations': data.restrictions_incomplete,
        'outputBytes': args.output.stat().st_size,
        'method': 'whole ways intersecting the highway coverage extent; residential/unclassified/living_street roads in explicit municipal detail boxes; complete restriction relations only',
        'limits': 'Not every residential street in the expanded region is included. OSM mapping is not a complete source of posted speed limits, lane counts, signal plans, or turning counts.'
    }
    report_path = args.output.with_suffix('.manifest.json')
    report_path.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
