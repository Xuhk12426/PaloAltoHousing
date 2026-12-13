"""Exercise the resident-first flow in hosted and network-disabled file editions."""
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
HOST = os.environ.get('PAH_TEST_URL','http://127.0.0.1:8876/')
OFFLINE = Path(os.environ.get('PAH_OFFLINE',DIST / 'PaloAltoHousing.html')).resolve()


def exercise(engine, browser, edition, width, height):
    offline = edition == 'offline'
    size = {'width':width,'height':height}
    context = browser.new_context(viewport=size,offline=offline and engine=='chromium',has_touch=width<900)
    if offline:
        context.route('http*://**/*',lambda request: request.abort())
    page = context.new_page()
    errors, requests = [], []
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.on('request',lambda request: requests.append(request.url) if request.url.startswith(('http:','https:')) else None)
    start=perf_counter()
    page.goto(OFFLINE.as_uri() if offline else HOST,wait_until='domcontentloaded')
    # Wait for the first meaningful result, not only markup.
    page.wait_for_function("document.getElementById('resident-finding').textContent.includes('net new homes') || document.getElementById('resident-finding').textContent.includes('net homes')")
    first_ms=round((perf_counter()-start)*1000)
    assert page.locator('nav button[aria-current]').inner_text()=='Overview'
    assert page.get_by_role('link',name='© OpenStreetMap contributors').is_visible()
    assert page.locator('#housing').is_hidden() and page.locator('#traffic').is_hidden()
    assert not any('/assets/' in url for url in requests)
    assert page.evaluate("roads.length===0 && performance.getEntriesByType('resource').every(r=>!r.name.includes('assets/'))")
    assert page.evaluate("document.documentElement.scrollWidth===innerWidth")
    name=f'{engine}-{edition}-{width}'
    if edition=='hosted':
        page.screenshot(path=DIST/f'resident-overview-{name}.png')

    page.get_by_role('link',name='Compare a drive').click()
    page.locator('#drive-origin').select_option('Cupertino')
    assert 'Sunnyvale via CA 85' in page.locator('#drive-destination').inner_text()
    if page.locator('#drive-scenario option[value="am-reconciled-100"]').count():
        assert page.locator('#drive-scenario').input_value()=='am-reconciled-100'
        page.locator('#drive-scenario').select_option('am-100')
    assert '0.39 min slower' in page.locator('#drive-readout').inner_text()
    page.locator('#drive-detail summary').click()
    assert page.get_by_role('columnheader',name='15-minute interval').is_visible()
    page.locator('#drive-detail summary').click()
    assert '1.5 hours more' in page.locator('#drive-annual').inner_text()
    page.locator('#drive-days').fill('10')
    assert '3 hours more' in page.locator('#drive-annual').inner_text()
    page.locator('#drive-period').select_option('pm')
    assert '0.01 min faster' in page.locator('#drive-readout').inner_text()
    assert page.locator('#drive-scenario option').count()==1
    assert 'evening' in page.locator('.resident-comparison').inner_text()
    page.locator('#drive-period').select_option('am')
    assert page.locator('#drive-scenario option').count() in (5,6)
    page.locator('#drive-scenario').select_option('am-expanded-100')
    assert '2,831 net homes' in page.locator('#resident-scenarios').inner_text()
    page.locator('#drive-scenario').select_option('am-100')
    page.locator('#cohort-group').select_option(label='Work trips that changed home endpoint')
    assert '139 of 193' in page.locator('#cohort-readout').inner_text()
    page.locator('#cohort-threshold').select_option('1')
    assert '19.54 min' in page.locator('#cohort-readout').inner_text()
    assert not any('/assets/' in url for url in requests)
    if edition=='hosted' and width==1440:
        page.locator('#commute').evaluate('element=>element.scrollIntoView()')
        page.screenshot(path=DIST/f'resident-commute-{name}.png')
    start=perf_counter()
    page.locator('#drive-on-map').click()
    page.wait_for_function("current?.id==='am-100' && !document.getElementById('road-panel').hidden && first.painted",timeout=90000)
    traffic_ms=round((perf_counter()-start)*1000)
    assert page.locator('#mode button[aria-pressed=true]').inner_text()=='Traffic Impact'
    assert page.locator('#impact-window').input_value()=='peak'
    assert not page.locator('#show-vehicles').is_checked()
    for mode in ('split','swipe'):
        page.locator(f'#mode [data-mode={mode}]').click()
        assert page.evaluate('first.view.x === second.view.x && first.view.span === second.view.span')
    page.locator('nav button[data-view=housing]').click()
    page.wait_for_function("atlas.painted && roads.length===167669")
    page.locator('#query').fill('Acacia')
    page.locator('#project-list button').click()
    assert page.locator('#project-detail').is_visible()
    page.locator('nav button[data-view=method]').click()
    assert page.get_by_role('heading',name='How the Overview compares a trip').is_visible()
    assert not errors, errors
    if offline:
        assert not requests,requests
    memory = page.evaluate('performance.memory?.usedJSHeapSize || null')
    context.close()
    return dict(engine=engine,edition=edition,size=size,overviewMs=first_ms,trafficMs=traffic_ms,jsHeap=memory,errors=errors)


with sync_playwright() as p:
    results=[]
    engines=os.environ.get('PAH_ENGINES','chromium').split(',')
    volumes=os.environ.get('PAH_EDITIONS','hosted,offline').split(',')
    for engine in engines:
        b=getattr(p,engine).launch()
        for edition in volumes:
            sizes=[(1440,900),(390,844),(844,390)] if engine=='chromium' else [(1440,900)]
            for width,height in sizes:
                result=exercise(engine,b,edition,width,height)
                results.append(result)
                print(json.dumps(result),flush=True)
        if 'hosted' in volumes:
            load=[]
            for _ in range(3):
                context=b.new_context(viewport={'width':1440,'height':900})
                page=context.new_page()
                start=perf_counter()
                page.goto(HOST,wait_until='domcontentloaded')
                page.wait_for_function("document.getElementById('resident-finding').textContent.includes('net new homes') || document.getElementById('resident-finding').textContent.includes('net homes')")
                load.append(round((perf_counter()-start)*1000))
                context.close()
            print(json.dumps({'engine':engine,'freshHostedMs':load,'medianMs':median(load)}),flush=True)
        b.close()
    (DIST/'resident-browser-results.json').write_text(json.dumps(results,indent=2)+'\n')
