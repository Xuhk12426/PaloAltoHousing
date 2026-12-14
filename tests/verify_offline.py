"""Playwright smoke and regression checks for the actual standalone artifact."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from time import perf_counter

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'dist'
SIZES=[(1280,800),(1366,768),(1440,900),(1920,1080),(390,844),(844,390)]

def capture(page, name):
    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    page.screenshot(path=str(OUT/name))

def check(browser, artifact, shots, engine, sizes, housing_only):
    results=[]
    for width,height in sizes:
        # Linux WPE rejects file:// when offline emulation is enabled.
        # Every HTTP(S) request is blocked before navigation in both engines.
        context=browser.new_context(viewport={'width':width,'height':height},offline=engine!='webkit')
        context.route('http*://**/*',lambda route:route.abort())
        page=context.new_page()
        errors,network=[],[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:network.append(request.url) if request.url.startswith(('http:','https:')) else None)
        start=perf_counter()
        page.goto(artifact.as_uri())
        page.locator('#commute').scroll_into_view_if_needed()
        page.wait_for_function("document.querySelector('#drive-origin').options.length >= 32")
        assert page.locator('#drive-origin optgroup').count()>5
        assert page.locator('#drive-destination optgroup').count()==page.locator('#drive-origin optgroup').count()
        assert page.locator('#drive-origin').input_value()=='san-jose-north'
        assert page.locator('#drive-destination').input_value()=='paloalto-downtown'
        assert 'Measured road stretch' in page.locator('#drive-readout').inner_text()
        page.locator('#drive-origin-search').fill('North San Jose')
        assert page.locator('#drive-origin option').count()==1
        page.locator('#drive-destination-search').fill('Downtown Palo Alto')
        assert page.locator('#drive-destination option').count()==1
        page.locator('#drive-swap').click()
        assert page.locator('#drive-origin-search').input_value()==''
        assert page.locator('#drive-destination-search').input_value()==''
        assert page.locator('#drive-origin').input_value()=='paloalto-downtown'
        assert page.locator('#drive-destination').input_value()=='san-jose-north'
        page.locator('#drive-origin-search').fill('area-that-does-not-exist')
        assert page.locator('#drive-origin option').count()==1
        assert page.locator('#drive-origin').input_value()==''
        assert page.locator('#drive-origin option').inner_text()=='No matching area'
        page.locator('#drive-origin-search').fill('')
        page.locator('#drive-destination-search').fill('')
        assert page.locator('#drive-origin option').count()==32
        page.locator('#drive-origin-search').fill('North San Jose')
        page.locator('#drive-destination-search').fill('Downtown Palo Alto')
        assert page.locator('#drive-origin').input_value()=='san-jose-north'
        assert page.locator('#drive-destination').input_value()=='paloalto-downtown'
        if page.locator('#drive-preferred option[value="us101"]').count():
            page.locator('#drive-preferred').select_option('us101')
            assert 'US' in page.locator('#drive-readout').inner_text()
            page.locator('#drive-on-map').click()
            page.wait_for_function('current?.id && first.routeHighlight?.size > 10')
            assert page.evaluate('first.routeHighlight.size === second.routeHighlight.size')
            page.locator('#road-panel button.close').click()
        page.locator("nav button[data-view='housing']").click()
        page.wait_for_selector('.project-row')
        assert page.title()=='Palo Alto Housing & Traffic Atlas'
        assert page.locator('.identity strong').inner_text()=='Palo Alto Housing & Traffic Atlas'
        assert page.locator('.identity small').inner_text()=='Housing development · Regional traffic analysis'
        assert page.locator('.brand-mark').count()==0 and page.locator('.course').count()==0
        assert page.locator('#mode button').all_inner_texts()==['Traffic Impact','Side-by-Side','Before/After Slider']
        assert page.locator('#mode button[aria-pressed="true"]').get_attribute('data-mode')=='diff'
        page.wait_for_function("roads.length > 0 && atlas.painted && !atlas.dirty && !atlas.queued")
        initial_ms=round((perf_counter()-start)*1000)
        assert page.locator('.project-row').count()>=40
        assert page.locator('#housing').is_visible()
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        if shots and width==1440:capture(page,f'{engine}-housing.png')
        page.locator('#query').fill('Acacia')
        assert page.locator('.project-row').count()==1
        page.locator('#stage').select_option('completed')
        assert page.locator('.project-row').count()==1
        page.locator('#affordability').select_option('restricted')
        assert page.locator('.project-row').count()==1
        page.locator('#unit-filter').select_option('50')
        assert page.get_by_text('No projects match').is_visible()
        page.locator('#unit-filter').select_option('0')
        page.locator('.project-row').click()
        assert '420 Acacia' in page.locator('#project-detail h2').inner_text()
        assert '3/6/2025' in page.locator('#project-detail').inner_text() or '2025-03-06' in page.locator('#project-detail').inner_text()
        assert page.locator('#project-detail a').count()>=2
        old=page.evaluate('atlas.view.span')
        page.locator('#atlas-map button[title="Zoom in"]').click()
        assert page.evaluate('atlas.view.span')<old
        page.locator('#atlas-map canvas.map-input').scroll_into_view_if_needed()
        pad=page.locator('#atlas-map canvas.map-input').bounding_box()
        x,y=pad['x']+pad['width']*.28,pad['y']+pad['height']*.42
        before=page.evaluate('atlas.view.x')
        if width<=720 or height<600:
            page.locator('#atlas-map canvas.map-input').press('ArrowLeft')
        else:
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+35,y+10,steps=6);page.mouse.up()
        assert page.evaluate('atlas.view.x')!=before
        page.locator('#atlas-map button[title="Reset map view"]').click()
        assert abs(page.evaluate('atlas.view.span')-.135)<.001
        page.locator('#atlas-map canvas.map-input').scroll_into_view_if_needed()
        pad=page.locator('#atlas-map canvas.map-input').bounding_box();cx,cy=round(pad['width']*.37),round(pad['height']*.44)
        before_geo=page.evaluate('([x,y])=>atlas.geo(x,y)',[cx,cy]);before_span=page.evaluate('atlas.view.span')
        page.evaluate('''([x,y])=>{window.__wheelAnchor=null;atlas.canvas.addEventListener('wheel',e=>window.__wheelAnchor=[e.offsetX,e.offsetY],{once:true});atlas.canvas.dispatchEvent(new WheelEvent('wheel',{deltaY:-80,clientX:x,clientY:y,bubbles:true,cancelable:true}))}''',[pad['x']+cx,pad['y']+cy])
        page.wait_for_function('(s)=>atlas.view.span<s',arg=before_span)
        anchor=page.evaluate('window.__wheelAnchor')
        after_geo=page.evaluate('([x,y])=>atlas.geo(x,y)',anchor)
        assert max(abs(a-b) for a,b in zip(before_geo,after_geo))<1e-7,'wheel zoom must preserve the geographic cursor anchor'
        page.evaluate('''deltas=>{for(const deltaY of deltas)atlas.canvas.dispatchEvent(new WheelEvent('wheel',{deltaY,clientX:innerWidth*.37,clientY:innerHeight*.44,bubbles:true,cancelable:true}))}''',[18,-18]*6)
        page.wait_for_timeout(260);settled_span=page.evaluate('atlas.view.span');page.wait_for_timeout(220)
        assert abs(page.evaluate('atlas.view.span')-settled_span)<1e-9,'coalesced wheel input must not continue after scrolling stops'
        page.locator('#atlas-map button[title="Reset map view"]').click();page.wait_for_timeout(160)
        page.locator('.project-row').click()
        page.locator('#project-detail button.close').click()
        page.locator('#atlas-map canvas.map-input').scroll_into_view_if_needed()
        page.wait_for_function('atlas.hits.some(h=>h.projects[0].id==="cd38f0cf")')
        coords=page.evaluate("""() => {
            const mark=atlas.hits.find(h=>h.projects[0].id==='cd38f0cf');
            const bounds=atlas.canvas.getBoundingClientRect();
            return [mark.x+bounds.x,mark.y+bounds.y];
        }""")
        page.mouse.click(*coords)
        assert '420 Acacia' in page.locator('#project-detail h2').inner_text()
        page.locator('#potential-sites').check()
        assert page.locator('#housing-legend').get_by_text('Potential site').is_visible()
        page.locator('#potential-sites').uncheck()
        if shots and width==1440:capture(page,f'{engine}-detail.png')
        result={'viewport':f'{width}x{height}','offlineLoadMs':initial_ms}
        if not housing_only:
            page.evaluate("document.querySelector('#show-vehicles').checked=false; document.querySelector('#show-vehicles').dispatchEvent(new Event('change',{bubbles:true}))")
            page.locator('#locate-traffic').click()
            page.locator('#mode button[data-mode="split"]').click()
            page.wait_for_function('current?.intervals?.length > 0 && baseline?.intervals?.length > 0')
            assert not page.evaluate('current.trajectory?.some(frame=>frame?.length>0) || baseline.trajectory?.some(frame=>frame?.length>0)')
            assert page.evaluate('first.frames===null && second.frames===null'), 'hidden vehicles must not be passed to the renderer'
            hidden_stats=page.evaluate("JSON.stringify({metrics:current.metrics,entries:current.intervals[0].entered.reduce((a,b)=>a+b,0),speeds:current.intervals[0].speed.reduce((a,b)=>a+b,0)})")
            before=page.evaluate('time')
            page.locator('#play').click()
            page.wait_for_function('(t)=>time>t',arg=before)
            assert page.evaluate('first.view.x===second.view.x && first.view.span===second.view.span')
            page.locator('#play').click()
            assert page.evaluate("JSON.stringify({metrics:current.metrics,entries:current.intervals[0].entered.reduce((a,b)=>a+b,0),speeds:current.intervals[0].speed.reduce((a,b)=>a+b,0)})") == hidden_stats
            page.locator('#show-vehicles').check()
            page.wait_for_function('current?.trajectory?.length > 1')
            assert page.evaluate("localStorage.getItem('paloaltohousing.showVehicles.v1')==='true'")
            assert page.locator('#second-wrap').is_visible()
            assert page.locator('#traffic-data > table').count()==1
            assert page.evaluate('current.allocation.units > 0')
            page.locator('#traffic .traffic-controls > details.toolbar-menu').last.locator('summary').first.click()
            page.get_by_text('Directional highway and arterial comparison', exact=True).click()
            page.locator('#corridor').select_option(label='CA 85 · Sunnyvale')
            assert 'CA 85' in page.locator('#corridor option:checked').inner_text()
            assert page.locator('#corridor-results h3').count()==2
            page.locator('#corridor-focus').click()
            assert page.evaluate('first.view.x===second.view.x')
            page.get_by_text('Directional highway and arterial comparison', exact=True).click()
            page.get_by_text('Household demand and sensitivity', exact=True).click()
            page.locator('#demand-homes').select_option('4000')
            assert '13,956' in page.locator('#demand-results').inner_text()
            page.get_by_text('Household demand and sensitivity', exact=True).click()
            page.locator('#mode button[data-mode="swipe"]').click()
            page.locator('#swipe-divider').fill('25')
            assert page.evaluate('getComputedStyle(document.querySelector("#second-wrap")).clipPath.includes("25%")')
            page.locator('#swipe-reset').click()
            assert page.locator('#swipe-divider').input_value()=='50'
            if shots and width==1440:capture(page,f'{engine}-swipe.png')
            page.locator('#mode button[data-mode="split"]').click()
            page.locator('#traffic .traffic-controls > details.toolbar-menu').first.locator('summary').click()
            page.locator('#swap-maps').click()
            assert 'Existing housing' in page.locator('#second-tag').inner_text()
            page.locator('#swap-maps').click()
            assert page.evaluate('current.trajectory.some(f=>f.length>0)')
            assert page.evaluate('Math.abs(first.view.x-second.view.x) < .0001')
            page.locator('#first-map button[title="Zoom in"]').click()
            assert page.evaluate('first.view.span===second.view.span')
            page.locator('#first-map button[title="Reset map view"]').click()
            page.wait_for_function('first.painted && !first.queued && !first.dirty')
            page.locator('#first-map canvas.map-input').scroll_into_view_if_needed()
            road_location=page.evaluate("""() => {
                const bounds=first.canvas.getBoundingClientRect();
                for (const i of first.visibleRoads) {
                    if (!first.traffic.seconds[i]) continue;
                    const c=roads[i].coords;
                    const [x,y]=first.screen((c[0]+c[2])/2,(c[1]+c[3])/2);
                    if(x>70&&x<bounds.width-18&&y>70&&y<bounds.height-85
                       &&first.hits.every(h=>Math.hypot(h.x-x,h.y-y)>20))return [x+bounds.x,y+bounds.y];
                }
                return null;
            }""")
            assert road_location
            page.mouse.click(*road_location)
            assert page.locator('#road-panel').is_visible()
            assert 'Directional SUMO segment' in page.locator('#road-panel').inner_text()
            page.locator('#road-panel button.close').click()
            page.locator('#traffic .traffic-controls > details.toolbar-menu').first.locator('summary').click()
            page.locator('#quality').select_option('0.5')
            assert page.evaluate('window.vehicleQuality()===0.5')
            page.locator('#quality').select_option('1')
            assert page.evaluate('window.vehicleQuality()===1')
            assert page.evaluate('first.frames!==null && current.trajectory.some(frame=>frame?.length>0)'), 'captured SUMO positions should be available to the visible vehicle renderer'
            page.locator('#speed').select_option('120')
            page.locator('#time').fill('1200')
            time1=page.locator('#clock').inner_text()
            page.locator('#play').click()
            page.wait_for_function('(t)=>time>t',arg=3030)
            page.locator('#play').click()
            assert page.locator('#clock').inner_text()!=time1 or page.evaluate('time>3030')
            page.locator('#scenario').select_option('am-0')
            page.wait_for_function('current.id==="am-0"')
            assert 'Existing housing' in page.locator('#second-tag').inner_text()
            if page.locator('#scenario option[value="am-25"]').count():
                page.locator('#scenario').select_option('am-25')
                page.wait_for_function('current.id==="am-25"')
                assert page.evaluate('current.allocation.units > 0 && current.allocation.units < 1000')
            if page.locator('#scenario option[value="am-expanded-100"]').count():
                page.locator('#scenario').select_option('am-expanded-100')
                page.wait_for_function('current.id==="am-expanded-100"')
                assert page.evaluate('current.allocation.units===2831 && current.allocation.estimatedUnits===463')
            page.locator('#scenario').select_option('am-100')
            page.wait_for_function('current.id==="am-100"')
            page.locator('#mode button[data-mode="diff"]').click()
            assert page.locator('#mode button[data-mode="diff"]').get_attribute('aria-pressed')=='true'
            assert 'Traffic impact' in page.locator('#first-tag').inner_text()
            assert 'insufficient data' in page.locator('#traffic-legend').inner_text()
            page.locator('#show-vehicles').uncheck()
            assert page.evaluate('first.frames===null && first.impact.results.length===roads.length')
            page.locator('#traffic .traffic-controls > details.toolbar-menu').first.evaluate('(el)=>el.open=true')
            page.locator('#impact-window').select_option('peak')
            page.locator('#impact-metric').select_option('volume')
            assert page.evaluate('''() => {
                const id=D.corridors.find(c=>c.label.startsWith('CA 85')).edges[0];
                const count=s=>s.intervals.reduce((n,i)=>n+i.entered[id]+i.departed[id],0);
                return impactState.results[id].delta===count(current)-count(baseline);
            }''')
            page.locator('#traffic .traffic-controls > details.toolbar-menu').last.evaluate('(el)=>el.open=true')
            page.locator('#impact-ranking button').first.click()
            assert page.locator('#road-panel').is_visible()
            page.locator('#road-panel button.close').click()
            page.locator('#traffic .traffic-controls > details.toolbar-menu').first.evaluate('(el)=>el.open=true')
            page.locator('#impact-metric').select_option('travel')
            assert page.evaluate('Math.abs(impactState.results[D.corridors.find(c=>c.label.startsWith("CA 85")).edges[0]].before-sectionSummary(baseline,D.corridors.find(c=>c.label.startsWith("CA 85")).edges[0]).travel)<0.01')
            page.locator('#impact-metric').select_option('percent')
            assert page.evaluate('Math.abs(impactState.results[D.corridors.find(c=>c.label.startsWith("CA 85")).edges[0]].delta-100*(impactState.results[D.corridors.find(c=>c.label.startsWith("CA 85")).edges[0]].after/impactState.results[D.corridors.find(c=>c.label.startsWith("CA 85")).edges[0]].before-1))<1e-9')
            page.locator('#impact-threshold').select_option('5')
            assert page.evaluate('impactState.threshold===5')
            page.locator('#impact-window').select_option('interval')
            page.locator('#show-vehicles').check()
            assert page.evaluate('first.frames!==null')
            page.wait_for_function('first.painted && !first.queued && !first.dirty')
            if shots and width==1440:capture(page,f'{engine}-difference.png')
            page.locator('#mode button[data-mode="split"]').click()
            assert page.locator('#second-wrap').is_visible()
            page.wait_for_function('first.painted && second.painted && !first.queued && !second.queued && !first.dirty && !second.dirty')
            if shots and width==1440:capture(page,f'{engine}-traffic.png')
            if page.locator('#period option[value="pm"]').count():
                page.locator('#period').select_option('pm')
                page.wait_for_function('current.id==="pm-100"')
                assert page.locator('#clock').inner_text().endswith('PM')
            result['medianCanvasRenderMs']=page.evaluate('''() => {
                const values=[];
                for (let i=0;i<12;i++) {
                    const t=performance.now();first.draw();second.draw();values.push(performance.now()-t);
                }
                return values.sort((a,b)=>a-b)[6];
            }''')
        page.locator('nav button[data-view="method"]').click()
        assert page.get_by_role('heading',name='Housing, work and distance').is_visible()
        assert page.get_by_role('heading',name='Targeted checks of reported road changes').is_visible()
        assert '392–394 vehicle-seconds' in page.locator('#methods').inner_text()
        assert page.locator('#methods a[href*="local-traffic-reruns.md"]').count()==1
        assert page.locator('#methods a').count()>15
        assert page.locator('#methods').get_by_text('Audit all 54 mapped housing projects').count()==1
        if not housing_only:
            page.reload()
            page.wait_for_selector('#resident-finding')
            assert page.locator('#show-vehicles').is_checked(), 'vehicle visibility preference should survive a file:// reload'
        assert not errors,errors
        assert not network,network
        results.append(result)
        context.close()
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--housing-only',action='store_true')
    parser.add_argument('--webkit',action='store_true')
    parser.add_argument('--viewport',choices=[f'{w}x{h}' for w,h in SIZES])
    parser.add_argument('--executable',help='Use an already installed browser executable, e.g. /usr/bin/chromium')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='palo-alto-offline-') as d:
        artifact=Path(d)/'PaloAltoHousing.html'
        try:
            # A hard link exercises file:// from an unrelated directory without
            # needing a second full-size copy of the standalone package.
            artifact.hardlink_to(OUT/artifact.name)
        except OSError:
            shutil.copyfile(OUT/artifact.name,artifact)
        with sync_playwright() as p:
            engine='webkit' if args.webkit else 'chromium'
            browser=p.webkit.launch(executable_path=args.executable) if args.webkit else p.chromium.launch(executable_path=args.executable,args=['--no-sandbox','--disable-dev-shm-usage'])
            sizes=[tuple(map(int,args.viewport.split('x')))] if args.viewport else ([(1440,900)] if args.webkit or args.housing_only else SIZES)
            results=check(browser,artifact,True,engine,sizes,args.housing_only)
            print(json.dumps({'engine':engine,'version':browser.version,'checks':results},indent=2))
            if not args.housing_only:(OUT/f'{engine}-verification.json').write_text(json.dumps({'engine':engine,'version':browser.version,'checks':results},indent=2))
            browser.close()
