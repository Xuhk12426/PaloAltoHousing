"""Focused browser checks for the classroom edition."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
    for edition, url in [
        ("hosted", os.getenv("PAH_TEST_URL", "http://127.0.0.1:8876/")),
        ("offline", Path(os.getenv("PAH_OFFLINE", ROOT / "dist/PaloAltoHousing.html")).as_uri()),
    ]:
        for width, height in [(1440, 900), (390, 844), (844, 390)]:
            context = browser.new_context(viewport={"width": width, "height": height}, offline=edition == "offline")
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            assert page.locator(".mast nav button").all_inner_texts() == ["Overview", "Housing", "Traffic map", "Methods"]
            page.get_by_role("button", name="Housing", exact=True).click()
            assert page.locator("#project-list button").count() == 54
            assert page.locator("#atlas-area").bounding_box()["height"] > height / 2
            if not page.locator("#project-list").is_visible():
                page.get_by_text("Find a project", exact=True).click()
            page.locator("#query").fill("Acacia")
            page.locator("#project-list button").click()
            assert page.locator("#project-detail").is_visible()
            page.screenshot(path=ROOT / f"dist/submission-housing-{edition}-{width}.png")
            page.get_by_role("button", name="Traffic map", exact=True).click()
            page.wait_for_function("first.impact?.results.length>0 && !first.queued")
            assert page.locator("#mode button").all_inner_texts() == ["Traffic Impact", "Side-by-Side", "Before/After Slider"]
            assert page.locator("#impact-metric").input_value() == "speed"
            assert not page.locator("#show-vehicles").is_checked()
            assert not page.locator("#traffic-data").is_visible()
            assert not page.locator("#impact-controls").is_visible()
            assert page.locator("#traffic-maps").bounding_box()["height"] > height / 2
            assert page.evaluate("document.documentElement.scrollWidth===innerWidth")
            page.screenshot(path=ROOT / f"dist/submission-traffic-{edition}-{width}.png")
            page.get_by_text("Advanced Options", exact=True).click()
            page.locator("#expanded-scenarios").check()
            assert page.locator('#scenario option[value="am-expanded-100"]').count() == 1
            page.locator("#impact-metric").select_option("volume")
            page.locator("#impact-window").select_option("peak")
            assert page.evaluate("""() => {
                const edge=D.corridors.at(-1).edges[0];
                const sum=s=>s.intervals.reduce((n,i)=>n+i.entered[edge]+i.departed[edge],0);
                return impactState.results[edge].delta===sum(current)-sum(baseline);
            }""")
            page.get_by_text("Details", exact=True).click()
            page.locator("#impact-ranking button").first.click()
            assert page.locator("#road-panel").is_visible()
            page.locator("#road-panel .close").click()
            for mode in ["split", "swipe"]:
                page.locator(f'#mode [data-mode="{mode}"]').click()
                assert page.locator("#second-wrap").is_visible()
            page.locator("#play").click()
            page.wait_for_function("playing")
            page.locator("#play").click()
            if page.evaluate("D.expandedRegionalModel"):
                assert page.evaluate("""() => roads.length===167669 && D.scenarios.length>=8 &&
                    new Set(D.scenarios.map(s=>s.captureProbability+':'+s.stride)).size===1""")
                for period, options in [("am", ["0", "25", "50", "75", "100", "expanded-100"]),
                                        ("pm", ["0", "100"])]:
                    page.locator("#period").select_option(period)
                    if period=="am" and page.locator('#scenario option[value="am-reconciled-100"]').count():
                        options.append("reconciled-100")
                    for option in options:
                        sid=f"{period}-{option}"
                        page.locator("#scenario").select_option(sid)
                        page.wait_for_function("sid => current?.id===sid && current.intervals?.length===8", arg=sid)
                        assert page.evaluate("current.metrics.scheduled===baseline.metrics.scheduled")
                    page.locator("#show-vehicles").check()
                    page.wait_for_function("current.trajectory?.some(frame=>frame?.length)")
                    page.locator("#show-vehicles").uncheck()
            page.get_by_role("button", name="Methods", exact=True).click()
            assert page.get_by_role("heading", name="Housing, work and distance").is_visible()
            assert not errors, errors
            print(edition, width, "passed", flush=True)
            context.close()
