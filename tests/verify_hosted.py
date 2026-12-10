"""Check the hosted build has real app assets and all scenario chunks."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'dist/site'
page=(SITE/'index.html').read_text()
assert 'src="./map.js?v=' in page
assert 'src="./app.js?v=' in page
assert 'src="./method.js?v=' in page
assert 'href="./styles.css?v=' in page
assert '/* MAP */' not in page and '/* APP */' not in page
assert '<script defer' in page
assert 'let offset=0;' in (ROOT/'web/app.js').read_text()
for name in ('map.js','app.js','method.js','styles.css'):
    assert (SITE/name).is_file() and (SITE/name).stat().st_size>100
manifest=json.loads((ROOT/'data/processed/playback/manifest.json').read_text())
assert len(manifest['scenarios'])==8
for scenario in manifest['scenarios']:
    sid=scenario['id'];summary=SITE/f'assets/scenarios/{sid}.json.gz'
    assert summary.is_file()
    chunks=list((SITE/'assets/scenarios'/sid).glob('*.bin.gz'))
    assert len(chunks)==scenario['chunks']
    assert max(p.stat().st_size for p in chunks)<100_000_000
total=sum(p.stat().st_size for p in SITE.rglob('*') if p.is_file())
assert total<1_000_000_000
print(json.dumps({'scenarios':len(manifest['scenarios']),'files':sum(p.is_file() for p in SITE.rglob('*')),'bytes':total},indent=2))
