"""Exercise the current release in Chromium, including a network-disabled file."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
URL=os.getenv('PAH_TEST_URL','http://127.0.0.1:8887/')
ARTIFACT=Path(os.getenv('PAH_OFFLINE',ROOT/'dist/PaloAltoHousing.html')).resolve()


def check(browser,url,viewport,offline):
    ctx=browser.new_context(offline=offline,viewport=viewport)
    page=ctx.new_page()
    errors=[]
    http=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda request:http.append(request.url) if request.url.startswith(('https:','http:')) else None)
    page.goto(url,wait_until='domcontentloaded',timeout=90000)
    assert '3,725 modeled net homes' in page.locator('#resident-finding').inner_text()
    assert '0.09%' in page.locator('#resident-finding').inner_text()
    assert page.locator('#drive-scenario').input_value()=='am-reconciled-100'
    assert page.locator('#drive-scenario option[value="am-100"]').count()==1
    assert '200 of 306' in page.locator('#resident-cohorts').inner_text()
    if page.evaluate('Boolean(D.relocationSensitivity)'):
        assert 'reverses both morning results' in page.locator('#resident-finding').inner_text()
        page.get_by_text('How sensitive is the morning result to who moves?',exact=True).click()
        comparison=page.get_by_role('table',name='Relocation sensitivity')
        assert comparison.is_visible()
        assert comparison.get_by_role('row').count()==5
        for name in ('Lower access influence','Higher access influence and mode shift',
                     'More movers traveling in the modeled hours'):
            assert comparison.get_by_role('rowheader',name=name).is_visible()
    assert not any('assets/scenarios' in loc for loc in http)
    assert page.evaluate('document.documentElement.scrollWidth===innerWidth')
    page.locator('#drive-on-map').click()
    page.wait_for_function("current?.id==='am-reconciled-100' && current.intervals?.length===8",timeout=90000)
    assert page.evaluate("current.metrics.scheduled===baseline.metrics.scheduled && current.metrics.arrived===141779")
    page.locator('#mode button[data-mode="diff"]').click()
    page.wait_for_function("impactState?.current?.id==='am-reconciled-100' && first.impact")
    reliability=page.evaluate("""() => {
      const flags=D.impactReliability.edges;
      const muted=Object.entries(flags).filter(([id,x])=>x.defaultMuted);
      const unstable=muted.filter(([,x])=>x.seedSensitive);
      const short=muted.find(([,x])=>x.shortLowExposure);
      const stableQueue=Object.entries(flags).find(([,x])=>x.road==='East Trimble Road'&&x.lengthM===188);
      return {count:Object.keys(flags).length,muted:muted.length,unstable:unstable.length,
        shortId:short?.[0],shortSuppressed:short&&impactState.results[short[0]].suppressed,
        unstableSuppressed:unstable.every(([id])=>impactState.results[id].suppressed),
        stableQueueId:stableQueue?.[0],stableQueueSuppressed:stableQueue&&impactState.results[stableQueue[0]].suppressed,
        raw:document.querySelector('#impact-raw').checked,
        metrics:JSON.stringify(current.metrics)};
    }""")
    assert reliability['count']==22 and reliability['muted']>0
    assert reliability['unstable']>0 and reliability['unstableSuppressed']
    assert reliability['shortSuppressed'] and not reliability['stableQueueSuppressed']
    page.locator('#traffic .traffic-controls > details.toolbar-menu').first.locator('summary').click()
    measurements=page.evaluate("""() => {
      const ids=Object.keys(D.impactReliability.edges).filter(id=>D.impactReliability.edges[id].defaultMuted);
      return ids.map(id=>[id,impactState.results[id].before,impactState.results[id].after,impactState.results[id].delta]);
    }""")
    page.locator('#impact-raw').check()
    assert page.evaluate("impactState.raw===true && Object.keys(D.impactReliability.edges).filter(id=>D.impactReliability.edges[id].defaultMuted).every(id=>!impactState.results[id].suppressed)")
    assert page.evaluate("JSON.stringify(current.metrics)")==reliability['metrics']
    assert page.evaluate("""m=>JSON.stringify(m)===JSON.stringify(Object.keys(D.impactReliability.edges)
      .filter(id=>D.impactReliability.edges[id].defaultMuted)
      .map(id=>[id,impactState.results[id].before,impactState.results[id].after,impactState.results[id].delta]))""",measurements)
    page.locator('#traffic .traffic-controls > details.toolbar-menu').first.locator('summary').click()
    page.evaluate('id=>selectRoad(Number(id))',reliability['shortId'])
    raw_detail=page.locator('#road-panel').inner_text()
    assert 'diagnostic seeds produced' in raw_detail and 'Raw production measurements remain shown here' in raw_detail, raw_detail
    assert '-57.84' in raw_detail and '-56.24' in raw_detail
    page.locator('#road-panel button.close').click()
    page.locator('#traffic .traffic-controls > details.toolbar-menu').first.locator('summary').click()
    page.locator('#impact-raw').uncheck()
    page.locator('#traffic .traffic-controls > details.toolbar-menu').first.locator('summary').click()
    for mode in ['split','swipe','diff']:
        page.locator(f'#mode button[data-mode="{mode}"]').click()
        assert page.evaluate('first.view.x===second.view.x && first.view.span===second.view.span')
    page.locator('#show-vehicles').check()
    page.wait_for_function("current.trajectory?.some(frame=>frame?.length)",timeout=90000)
    page.locator('#show-vehicles').uncheck()
    page.locator('nav button[data-view=housing]').click()
    page.locator('#query').fill('640 Waverley')
    page.locator('#project-list button').click()
    assert '3 modeled net homes' in page.locator('#project-detail').inner_text()
    page.locator('nav button[data-view=method]').click()
    assert page.get_by_role('heading',name='Reconciled pipeline and mover assumptions').is_visible()
    if page.evaluate('Boolean(D.caltransAudit)'):
        assert page.get_by_role('cell',name='−82.6%',exact=True).count()+page.get_by_role('cell',name='-82.6%',exact=True).count()==1
    assert not errors,errors
    if offline:
        assert not http,http
    print('offline' if offline else 'hosted',viewport,'verified',flush=True)
    ctx.close()


if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for size in ({'width':1440,'height':900},{'width':390,'height':844}):
            check(browser,URL,size,False)
            check(browser,ARTIFACT.as_uri(),size,True)
        browser.close()
