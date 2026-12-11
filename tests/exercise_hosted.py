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
        housing_ms = round(1000*(perf_counter()-start))
        assert len(page.locator(".project-row").all()) == 54
        assert not any("/assets/scenarios/" in url for url in requests)
        page.locator(".project-row").first.click()
        assert page.locator("#project-detail").is_visible()
        page.locator("#project-detail .close").click()
        start = perf_counter()
        page.get_by_role("button", name="Traffic Simulation", exact=True).click()
        page.wait_for_function("current?.trajectory?.some(frame=>frame?.length>0)", timeout=45000)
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
        assert not errors, errors
        results.append(dict(viewport=[width,height], housingMs=housing_ms, trafficMs=traffic_ms,
                            playbackFps=round(median(fps),1), playbackQuality="Maximum",
                            scenarioRequests=len([u for u in requests if "/assets/scenarios/" in u])))
        page.close()
    print(json.dumps(results, indent=2))
