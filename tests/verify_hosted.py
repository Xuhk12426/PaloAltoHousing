"""Check the hosted build has real app assets and all scenario chunks."""
import gzip
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'dist/site'
page=(SITE/'index.html').read_text()
assert 'src="./map.js?v=' in page
assert 'src="./app.js?v=' in page
assert 'src="./method.js?v=' in page
assert 'src="./resident.js?v=' in page
assert 'href="./styles.css?v=' in page
assert '/* MAP */' not in page and '/* APP */' not in page
assert '<script defer' in page
assert 'let offset=0;' in (ROOT/'web/app.js').read_text()
for name in ('map.js','app.js','method.js','resident.js','styles.css'):
    assert (SITE/name).is_file() and (SITE/name).stat().st_size>100
assert 'Targeted checks of reported road changes' in (SITE/'method.js').read_text()
manifest=json.loads(page.split('id="payload"',1)[1].split('>',1)[1].split('</script>',1)[0])
assert 'network' not in manifest and 'resident' in manifest and 'cohorts' in manifest
assert manifest['networkAsset'].startswith('./assets/network.json.gz')
assert manifest['geographicLocationCount']==32
assert 'impact-filter-bar' in page and 'Improvements only' in page
assert 'PaloAltoHousing.html' not in page
assert manifest['reconciledPairs']['groups']['paloAltoWorkTrips']['scheduled']==7864
assert manifest['reconciledPairs']['groups']['paloAltoWorkTrips']['matched']==5097
assert manifest['reconciledPairs']['groups']['paloAltoWorkplace']['matched']==46
reliability=manifest['impactReliability']
assert reliability['scenario']=='am-reconciled-100'
assert len(reliability['edges'])==23
assert sum(edge['defaultMuted'] for edge in reliability['edges'].values())==18
assert '22 specifically audited links' in reliability['method']
assert reliability['edges']['135571']['edgeId']=='860806079'
assert reliability['edges']['135571']['defaultMuted'] is True
east_trimble=[edge for edge in reliability['edges'].values() if edge['road']=='East Trimble Road']
assert any(edge['lengthM']==188 and not edge['defaultMuted'] for edge in east_trimble)
route_path=SITE/manifest['geographicRoutesAsset'].split('?')[0].removeprefix('./')
assert route_path.is_file()
with gzip.open(route_path,'rt') as handle:
    route_data=json.load(handle)
assert len(route_data['locations'])==32 and len(route_data['routes'])>=4000
with gzip.open(SITE/'assets/network.json.gz','rt') as source:
    assert 'packedEdges' in json.load(source)
assert len(manifest['scenarios']) in (8,9)
for scenario in manifest['scenarios']:
    sid=scenario['id'];summary=SITE/f'assets/scenarios/{sid}.json.gz'
    assert summary.is_file()
    chunks=list((SITE/'assets/scenarios'/sid).glob('*.bin.gz'))
    with gzip.open(summary,'rt') as handle:
        asset=json.load(handle)
    assert len(chunks)==len(asset['fcdChunks'])
    assert sum(chunk['count'] for chunk in asset['fcdChunks'])==asset['frames']
    assert asset['captureProbability']==scenario['captureProbability']
    assert asset['stride']==scenario['stride']
    assert max(p.stat().st_size for p in chunks)<100_000_000
total=sum(p.stat().st_size for p in SITE.rglob('*') if p.is_file())
assert total<1_000_000_000
print(json.dumps({'scenarios':len(manifest['scenarios']),'files':sum(p.is_file() for p in SITE.rglob('*')),'bytes':total},indent=2))
