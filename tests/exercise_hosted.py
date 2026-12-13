"""Focused browser regression for hosted map navigation and comparison modes."""
import json
import os
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
results = []

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width, height in [(1440, 900), (390, 844), (844, 390)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests.append(request.url))
        start = perf_counter()
        page.goto(os.environ.get("PAH_TEST_URL", "http://127.0.0.1:8876/"))
        page.locator("nav button[data-view='housing']").click()
        page.wait_for_selector(".project-row")
        page.wait_for_function("roads.length > 0 && atlas.painted && !atlas.dirty && !atlas.queued")
        housing_ms = round((perf_counter() - start) * 1000)

        assert page.title() == "Palo Alto Housing & Traffic Atlas"
        assert page.locator(".identity strong").inner_text() == "Palo Alto Housing & Traffic Atlas"
        assert page.locator(".identity small").inner_text() == "Housing development · Regional traffic analysis"
        assert page.locator(".brand-mark").count() == 0 and page.locator(".course").count() == 0
        assert len(page.locator(".project-row").all()) == 54
        assert not any("/assets/scenarios/" in url for url in requests), "housing view must not preload traffic data"
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

        # Exercise camera movement on Housing without opening traffic scenarios.
        page.locator("#atlas-map button[title='Zoom in']").click()
        canvas = page.locator("#atlas-map canvas.map-input")
        bounds = canvas.bounding_box()
        before_x = page.evaluate("atlas.view.x")
        if width <= 720 or height < 600:
            canvas.press("ArrowLeft")
        else:
            x, y = bounds["x"] + bounds["width"] * .6, bounds["y"] + bounds["height"] * .5
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 30, y + 8, steps=5)
            page.mouse.up()
        assert page.evaluate("atlas.view.x") != before_x
        page.wait_for_function("atlas.painted && !atlas.dirty && !atlas.queued", timeout=5000)

        page.locator("button[data-view='traffic']").click()
        assert page.locator("#mode button[aria-pressed='true']").get_attribute("data-mode") == "diff"
        assert page.locator("#show-vehicles").is_checked() is False
        page.wait_for_function("current?.intervals?.length > 0 && baseline?.intervals?.length > 0", timeout=90000)
        assert not page.evaluate("current.trajectory?.some(frame=>frame?.length>0) || baseline.trajectory?.some(frame=>frame?.length>0)")
        assert not any(".bin.gz" in url for url in requests), "hidden vehicles should avoid trajectory downloads"

        # Compare all camera modes and playback while ensuring map cameras stay aligned.
        for mode in ("split", "swipe", "diff"):
            page.locator(f"#mode [data-mode='{mode}']").click()
            page.wait_for_timeout(80)
            assert page.evaluate("first.view.x === second.view.x && first.view.span === second.view.span")
        page.locator("#mode [data-mode='split']").click()
        page.locator("#play").click()
        previous = page.evaluate("time")
        page.wait_for_function("t => time > t", arg=previous)
        page.locator("#play").click()
        assert page.evaluate("first.view.x === second.view.x && first.view.span === second.view.span")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert not errors, errors

        results.append({"viewport": [width, height], "housingLoadMs": housing_ms,
                        "trafficScenarioLoaded": True, "externalRequests": len([u for u in requests if u.startswith("http")]),
                        "pageErrors": errors})
        page.close()
    browser.close()

print(json.dumps(results, indent=2))
