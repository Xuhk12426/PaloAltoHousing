"""Browser regression for hosted scenario loading, the slider and directional sections."""
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    results = []
    for width, height in [(1440, 900), (390, 844), (844, 390)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests.append(request.url))
        start = perf_counter()
        page.goto(os.environ.get("PAH_TEST_URL", "http://127.0.0.1:8876/"))
        page.wait_for_selector(".project-row")
        assert page.title() == "Palo Alto Housing & Traffic Atlas"
        assert page.locator(".identity strong").inner_text() == "Palo Alto Housing & Traffic Atlas"
        assert page.locator(".identity small").inner_text() == "Housing development · Regional traffic analysis"
        assert page.locator(".brand-mark").count() == 0 and page.locator(".course").count() == 0
        assert page.locator('#mode button').all_inner_texts() == ["Traffic Impact", "Side-by-Side", "Before/After Slider", "Single Map"]
        assert page.locator('#mode button[aria-pressed="true"]').get_attribute("data-mode") == "diff"
        housing_ms = round(1000*(perf_counter()-start))
        assert len(page.locator(".project-row").all()) == 54
        assert not any("/assets/scenarios/" in url for url in requests)
        page.locator(".project-row").first.click()
        assert page.locator("#project-detail").is_visible()
        page.locator("#project-detail .close").click()
        page.evaluate("document.querySelector('#show-vehicles').checked=false; document.querySelector('#show-vehicles').dispatchEvent(new Event('change',{bubbles:true}))")
        start = perf_counter()
        page.get_by_role("button", name="Traffic Simulation", exact=True).click()
        assert page.locator('#mode button[aria-pressed="true"]').get_attribute("data-mode") == "diff"
        page.locator('#mode [data-mode="split"]').click()
        page.wait_for_function("current?.intervals?.length>0 && baseline?.intervals?.length>0", timeout=45000)
        assert not page.evaluate("current.trajectory?.some(frame=>frame?.length>0) || baseline.trajectory?.some(frame=>frame?.length>0)")
        assert not any(".bin.gz" in url for url in requests), "hidden vehicles should not request trajectory chunks"
        base_measure = page.evaluate("JSON.stringify({entries:baseline.intervals[0].entered.reduce((a,b)=>a+b,0),speed:baseline.intervals[0].speed.reduce((a,b)=>a+b,0),scheduled:baseline.metrics.scheduled,departed:baseline.metrics.departed})")
        previous = page.evaluate("time")
        page.locator("#play").click()
        page.wait_for_function("(previous)=>time>previous+30", arg=previous)
        assert page.evaluate("first.view.x===second.view.x && first.view.span===second.view.span")
        page.locator("#play").click()
        assert page.evaluate("JSON.stringify({entries:baseline.intervals[0].entered.reduce((a,b)=>a+b,0),speed:baseline.intervals[0].speed.reduce((a,b)=>a+b,0),scheduled:baseline.metrics.scheduled,departed:baseline.metrics.departed})") == base_measure
        assert "Vehicle markers hidden" in page.locator("#vehicle-representation").inner_text()
        page.locator('#show-vehicles').check()
        page.wait_for_function("current?.trajectory?.some(frame=>frame?.length>0)", timeout=45000)
        assert page.evaluate("localStorage.getItem('paloaltohousing.showVehicles.v1')") == "true"
        traffic_ms = round(1000*(perf_counter()-start))
        page.locator('#mode [data-mode="swipe"]').click()
        page.locator("#swipe-divider").fill("35")
        assert page.locator("#swipe-divider").input_value() == "35"
        page.locator("#swipe-divider").press("ArrowRight")
        assert page.locator("#swipe-divider").input_value() == "36"
        page.locator("#swipe-reset").click()
        assert page.locator("#swipe-divider").input_value() == "50"
        page.wait_for_function("Math.abs(first.w-second.w)<1 && first.view.x===second.view.x")
        page.locator("#first-map button").first.click()
        assert page.evaluate("first.view.span===second.view.span")
        page.locator("#quality").select_option("1")
        page.locator("#play").click()
        previous = page.evaluate("time")
        page.wait_for_function("(previous)=>time>previous+30", arg=previous)
        fps = [page.evaluate("playbackFps") for _ in range(5)]
        page.locator("#play").click()
        page.locator("#time").fill("1800")
        page.get_by_text("Directional highway and arterial comparison", exact=True).click()
        page.locator("#corridor").select_option("6")
        assert page.evaluate("sectionSummary(baseline,33563).entries") == 2933
        assert page.evaluate("sectionSummary(current,33563).entries") == 2932
        page.locator("#corridor-focus").click()
        assert page.evaluate("first.view.x===second.view.x")
        if width == 1440:
            page.screenshot(path=str(root/"dist/hosted-ca85-slider.png"))
        page.get_by_text("Household demand and sensitivity", exact=True).click()
        page.locator("#demand-homes").select_option("4000")
        assert "13,956" in page.locator("#demand-results").inner_text()
        page.locator('#mode [data-mode="split"]').click()
        page.locator("#swap-maps").click()
        assert "Existing housing" in page.locator("#second-tag").inner_text()
        page.locator("#palo-focus").click()
        page.locator("#time").fill("1800")
        if width in (1440, 390):
            page.screenshot(path=str(root/f"dist/hosted-palo-alto-{width}.png"))
        assert page.evaluate("document.documentElement.scrollWidth===innerWidth")
        page.locator('#mode [data-mode="diff"]').click()
        page.locator('#show-vehicles').uncheck()
        page.locator('#impact-window').select_option('peak')
        page.locator('#impact-metric').select_option('volume')
        assert page.evaluate('first.frames===null && impactState.results[33563].delta===-1')
        page.locator('#impact-ranking button').first.click()
        assert page.locator('#road-panel').is_visible()
        assert page.evaluate("document.documentElement.scrollWidth===innerWidth")
        page.locator('#show-vehicles').check()
        page.reload()
        page.wait_for_selector('.project-row')
        assert page.locator('#show-vehicles').is_checked(), "vehicle visibility preference should survive reload"
        assert not errors, errors
        results.append(dict(viewport=[width,height], housingMs=housing_ms, trafficMs=traffic_ms,
                            playbackFps=round(median(fps),1), playbackQuality="Maximum",
                            scenarioRequests=len([u for u in requests if "/assets/scenarios/" in u])))
        page.close()
    print(json.dumps(results, indent=2))
