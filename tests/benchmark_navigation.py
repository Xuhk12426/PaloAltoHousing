"""Measure real browser map navigation and renderer work on the standalone edition."""
import argparse
import json
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

def summary(frames,base,draw,elapsed):
    frames=sorted(frames)
    pct=lambda q: round(frames[min(len(frames)-1,round((len(frames)-1)*q))],2) if frames else None
    return {'elapsedMs':round(elapsed,1),'frames':len(frames),'fpsMedian':round(1000/median(frames),1) if frames else None,
            'frameMsMedian':pct(.5),'frameMsP95':pct(.95),'framesOver24ms':sum(x>24 for x in frames),
            'frameMsMax':round(max(frames),2) if frames else None,'baseRebuilds':len(base),
            'baseMsMedian':round(median(base),2) if base else 0,'baseMsP95':round(sorted(base)[round((len(base)-1)*.95)],2) if base else 0,
            'drawMsMedian':round(median(draw),2) if draw else 0,'drawMsP95':round(sorted(draw)[round((len(draw)-1)*.95)],2) if draw else 0}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--file',type=Path,default=ROOT/'dist/PaloAltoHousing.html');parser.add_argument('--output',type=Path);parser.add_argument('--housing-only',action='store_true');parser.add_argument('--width',type=int,default=1440);parser.add_argument('--height',type=int,default=900);args=parser.parse_args()
    result={'artifactBytes':args.file.stat().st_size,'viewport':f'{args.width}x{args.height}'}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=['--no-sandbox','--disable-dev-shm-usage','--js-flags=--expose-gc'])
        page=browser.new_page(viewport={'width':args.width,'height':args.height});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        start=perf_counter();page.goto(args.file.resolve().as_uri());page.locator("nav button[data-view='housing']").click();page.wait_for_function('roads.length&&atlas.painted&&!atlas.dirty&&!atlas.queued');result['initialLoadMs']=round((perf_counter()-start)*1000,1)
        page.evaluate('''()=>{window.__mapPerf={active:false,frames:[],base:[],draw:[]};window.__mapSequence=0;const p=Object.getPrototypeOf(atlas),b=p.drawBase,d=p.draw;p.drawBase=function(){const t=performance.now(),v=b.call(this);if(__mapPerf.active)__mapPerf.base.push(performance.now()-t);return v};p.draw=function(){const t=performance.now(),v=d.call(this);if(__mapPerf.active)__mapPerf.draw.push(performance.now()-t);return v};window.__mapStart=()=>{const seq=++__mapSequence;__mapPerf={active:true,frames:[],base:[],draw:[]};let last=0;function tick(t){if(!__mapPerf.active||seq!==__mapSequence)return;if(last)__mapPerf.frames.push(t-last);last=t;requestAnimationFrame(tick)}requestAnimationFrame(tick)};window.__mapStop=elapsed=>{__mapPerf.active=false;++__mapSequence;return {frames:__mapPerf.frames,base:__mapPerf.base,draw:__mapPerf.draw,elapsed}}}''')
        canvas='canvas[aria-label^="Geographic map"]'
        box=page.locator('#atlas-map '+canvas).bounding_box();cx=box['x']+box['width']*.52;cy=box['y']+box['height']*.48
        def run(name,action,dwell=250):
            page.evaluate('__mapStart()');t=perf_counter();action();page.wait_for_timeout(dwell);elapsed=(perf_counter()-t)*1000
            vals=page.evaluate('elapsed=>__mapStop(elapsed)',elapsed);result[name]=summary(vals['frames'],vals['base'],vals['draw'],vals['elapsed'])
        def drag():
            page.mouse.move(cx,cy);page.mouse.down()
            for i in range(80):page.mouse.move(cx+i*1.8,cy+(i%15)*.6,steps=1)
            page.mouse.up()
        def wheel(direction,alternate=False):
            page.evaluate('''({x,y,direction,alternate})=>new Promise(resolve=>{const c=document.querySelector('#atlas-map canvas[aria-label^="Geographic map"]');let i=0;function step(){const sign=alternate?(i%2?1:-1):direction;c.dispatchEvent(new WheelEvent('wheel',{deltaY:sign*24,clientX:x,clientY:y,bubbles:true,cancelable:true}));if(++i<90)requestAnimationFrame(step);else resolve()}step()})''',{'x':cx,'y':cy,'direction':direction,'alternate':alternate})
        run('housingDrag',drag,350);run('housingRapidZoomIn',lambda:wheel(-1),350);run('housingAlternatingZoom',lambda:wheel(1,True),350)
        if not args.housing_only:
            page.locator('nav button[data-view="traffic"]').click();page.wait_for_function('current?.intervals?.length>0 && baseline?.intervals?.length>0');page.wait_for_timeout(500)
            run('trafficPausedVehiclesOff',drag,300)
            page.locator('#show-vehicles').check();page.wait_for_function('current.trajectory?.some(f=>f?.length>0)');page.wait_for_timeout(500)
            run('trafficPausedVehiclesOn',lambda:wheel(-1),300)
            page.locator('#play').click();page.wait_for_timeout(100)
            run('trafficPlayingVehiclesOn',drag,300);page.locator('#play').click()
            page.locator('#mode button[data-mode="split"]').click();page.wait_for_timeout(200)
            run('sideBySideNavigation',drag,300)
            page.locator('#mode button[data-mode="swipe"]').click();page.wait_for_timeout(200)
            run('sliderNavigation',lambda:wheel(1,True),300)
        result['browserVersion']=browser.version;result['errors']=errors;result['heapBytesBeforeGc']=page.evaluate('performance.memory?.usedJSHeapSize??null');result['heapBytesAfterGc']=page.evaluate('()=>{window.gc?.();return performance.memory?.usedJSHeapSize??null}')
        browser.close()
    if args.output:args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
