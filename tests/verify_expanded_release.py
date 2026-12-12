"""Verify exact expanded recording and numerical assets before publication."""
import base64
import gzip
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from expanded_release import load_expanded


def check():
    folder, network, settings, runs = load_expanded()
    road_count = len(network['edges'])
    assert road_count == 167669
    compressed_bytes = 0
    for run in runs:
        assert run['formatVersion'] == 2
        assert len(run['times']) == 8
        assert (run['first'], run['last'], run['interval']) == (1800, 9000, 900)
        assert run['frames'] == 7200 // settings['sampleSeconds'] + 1
        edge_data = gzip.decompress(base64.b64decode(run['edgeData'], validate=True))
        offset = 0
        for _ in run['times']:
            count, = struct.unpack_from('<I', edge_data, offset)
            offset += 4
            for edge, _, _, _, _ in struct.iter_unpack('<IIHII', edge_data[offset:offset + count * 18]):
                assert edge < road_count
            offset += count * 18
        assert offset == len(edge_data)
        position_counts = []
        seen_ids = set()
        for chunk in run['fcdChunks']:
            path = folder / chunk['path']
            compressed_bytes += path.stat().st_size
            with gzip.open(path, 'rb') as handle:
                for _ in range(chunk['count']):
                    size, = struct.unpack('<I', handle.read(4))
                    positions = handle.read(size * 8)
                    assert len(positions) == size * 8
                    previous_id = -1
                    for vid, x, y in struct.iter_unpack('<IHH', positions):
                        assert previous_id < vid < run['uniqueCapturedVehicles']
                        previous_id = vid
                        seen_ids.add(vid)
                        assert (
                            -122.43 <= network['origin'][0] + x / network['scale'] <= -121.66
                            and 37.15 <= network['origin'][1] + y / network['scale'] <= 37.66
                        )
                    position_counts.append(size)
                assert not handle.read(1)
        assert position_counts == run['frameCounts']
        assert len(seen_ids) == run['uniqueCapturedVehicles']
        assert max(position_counts) > 0
        print(run['id'], run['frames'], 'frames', len(seen_ids), 'captured vehicle IDs', flush=True)
    print('Total compressed trajectory bytes:', compressed_bytes)


if __name__ == '__main__':
    check()
