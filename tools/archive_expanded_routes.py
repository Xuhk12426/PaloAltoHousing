"""Archive additional committed route queries without duplicating the SQLite cache."""
import argparse
import gzip
import json
import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'data/processed/diagnostics'
FINGERPRINT = 'e907a773ba0db56e67e5a05d991fcbf93fd7c11a37ed4dccba1c25c5af51c449'
CACHE = ROOT / 'simulation/work/route-cache' / FINGERPRINT / 'routes.sqlite3'
OUTPUT = ARTIFACTS / 'expanded-route-batches' / FINGERPRINT


def read_batch(path):
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            yield json.loads(line)


def archive(watch):
    with gzip.open(ARTIFACTS / 'expanded-baseline-demand.json.gz', 'rt') as handle:
        committed = {(row[1], row[2]) for row in json.load(handle)['rows']}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for path in sorted(OUTPUT.glob('*.jsonl.gz')):
        committed.update((origin, destination) for origin, destination, _ in read_batch(path))

    while True:
        with sqlite3.connect(CACHE.as_uri() + '?mode=ro', uri=True) as db:
            total = db.execute('SELECT count(*) FROM routes').fetchone()[0]
            if total < len(committed):
                raise ValueError('Routing cache is missing already archived queries')
            if total > len(committed):
                additions = set()
                with NamedTemporaryFile(dir=OUTPUT, delete=False) as temp:
                    path = Path(temp.name)
                    with gzip.GzipFile(fileobj=temp, mode='wb', mtime=0, compresslevel=5) as out:
                        for origin, destination, route in db.execute('SELECT origin,destination,route FROM routes'):
                            key = (origin, destination)
                            if key not in committed:
                                additions.add(key)
                                out.write((json.dumps([origin, destination, route], separators=(',', ':')) + '\n').encode())
                if additions:
                    committed.update(additions)
                    path.rename(OUTPUT / f'{len(committed):07}.jsonl.gz')
                    print(f'Preserved {len(additions):,} additions, {len(committed):,} queries total', flush=True)
                else:
                    path.unlink()
        if not watch:
            break
        sleep(60)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--watch', action='store_true')
    archive(parser.parse_args().watch)
