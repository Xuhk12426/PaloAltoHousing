"""Focused Chromium checks for the resident Overview and Traffic Impact defaults."""
from pathlib import Path
from time import perf_counter
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
URL='http://127.0.0.1:8877/'


def exercise(browser,width,height):
    context=browser.new_context(viewport={'width':width,'height':height},has_touch=width<900)
    page=context.new_page();errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    start=perf_counter()
    page.goto(URL,wait_until='domcontentloaded',timeout=90000)
    page.wait_for_function("document.querySelector('#resident-finding').textContent.includes('net homes')")
    overview_ms=round((perf_counter()-start)*1000)
    page.locator('#commute').evaluate('(el)=>el.scrollIntoView()')
    page.wait_for_function("document.querySelector('#drive-origin option[value=\"san-jose-downtown\"]') && document.querySelector('#drive-destination option[value=\"sunnyvale-downtown\"]')")
    assert page.locator('#drive-origin').input_value()=='san-jose-downtown'
    assert page.locator('#drive-destination').input_value()=='sunnyvale-downtown'
    assert page.locator('#drive-preferred').input_value()=='any'
    assert page.locator('#drive-period').input_value()=='am'
    assert page.locator('#drive-scenario').input_value()=='am-reconciled-100'
    route=page.locator('#drive-readout').inner_text()
    for expected in ('Example benefiting commute','1.76 min faster','23.11 min','21.35 min','77.2% of this route','457 entries','360 vehicle-seconds'):
        assert expected in route,(expected,route)
    assert 'not a regional average' in route

    assert 'How does housing affect commutes to Palo Alto?' in page.locator('#resident-cohorts').inner_text()
    assert page.locator('#cohort-group').input_value()=='paloAltoWorkTrips'
    assert page.locator('#cohort-threshold').input_value()=='5'
    readout=page.locator('#cohort-readout').inner_text()
    for expected in ('5,097 of 7,864','Average: 25.81 → 25.62 min','median: 24.42 → 24.17 min (−0.25 min between medians)','167 (3.3%) faster','4,828 (94.7%) within 5 minutes','102 (2%) slower'):
        assert expected in readout,(expected,readout)
    page.locator('#cohort-group').select_option('paloAltoWorkplace')
    assert '46 of 60' in page.locator('#cohort-readout').inner_text()
    assert '22.02 min' in page.locator('#cohort-readout').inner_text()
    page.locator('#cohort-group').select_option('paloAltoWorkTrips')
    if width==1440:page.screenshot(path=str(ROOT/'dist/hosted-overview-default-route.png'),full_page=False)

    page.locator('#drive-on-map').click()
    traffic_start=perf_counter()
    page.wait_for_function("current?.id==='am-reconciled-100' && impactState?.results?.length>0",timeout=90000)
    traffic_ms=round((perf_counter()-traffic_start)*1000)
    assert page.locator('#impact-filter-bar').is_visible()
    assert page.locator('#impact-filter').input_value()=='improvements'
    assert 'Improvements only' in page.locator('#traffic-legend').inner_text()
    before=page.evaluate("JSON.stringify({metrics:current.metrics,values:impactState.results.map(r=>[r.before,r.after,r.delta,r.missing,r.neutral])})")
    page.locator('#impact-filter').select_option('deteriorations')
    assert page.evaluate("impactState.filter==='deteriorations' && first.impact.filter==='deteriorations'")
    assert page.evaluate("JSON.stringify({metrics:current.metrics,values:impactState.results.map(r=>[r.before,r.after,r.delta,r.missing,r.neutral])})")==before
    page.locator('#impact-filter').select_option('all')
    assert page.evaluate("impactState.filter==='all'")
    page.locator('#impact-filter').select_option('improvements')
    assert page.evaluate("impactState.filter==='improvements'")
    if width==1440:page.screenshot(path=str(ROOT/'dist/hosted-traffic-impact-filter.png'),full_page=False)
    if width==390:page.screenshot(path=str(ROOT/'dist/hosted-mobile-traffic-filter.png'),full_page=False)

    page.locator('nav button[data-view="overview"]').click()
    page.locator('#resident-corridors summary').click()
    assert 'Estimated segment time (sec)' in page.locator('#resident-corridors').inner_text()
    assert 'Slow minutes' not in page.locator('#resident-corridors').inner_text()
    assert 'Lower segment travel times are better' in page.locator('#resident-corridors').inner_text()
    assert 'Measured minutes below 60% of limit' not in page.locator('#resident-corridors').inner_text()

    assert page.locator('a[href*=\"PaloAltoHousing.html\"]').count()==0
    assert page.locator('.resident-footer a[download]').count()==0
    assert page.evaluate('document.documentElement.scrollWidth===innerWidth')
    assert not errors,errors
    context.close()
    print(f'Chromium {width}x{height}: verified; overview {overview_ms} ms, traffic metrics {traffic_ms} ms',flush=True)


with sync_playwright() as p:
    browser=p.chromium.launch()
    exercise(browser,1440,900)
    exercise(browser,390,844)
    browser.close()
