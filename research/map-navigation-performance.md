# Map navigation performance

The shared `AtlasMap` renderer uses two canvas layers. Roads, water, city limits, text labels and traffic impact styling live on an overscanned base canvas. During camera movement that canvas is translated and scaled by a compositor transform. The transparent input layer continues to draw markers, vehicles and map annotations in the current geographic camera. A settled zoom rebuilds the base at full detail; a pan reuses the same-scale base until the view reaches its overscan edge. A shared geographic grid index retrieves roads intersecting the viewport instead of scanning all 38,329 road segments on each camera update. Road label anchors are computed once when geometry is decoded, and impact-label candidates are reduced to the highest-priority candidate per screen cell before collision placement.

Pointer movement is coalesced into animation-frame camera updates. Wheel deltas accumulate into a single pending zoom, preserving the geographic point under the cursor and avoiding a queue of stale events. Touch pinch follows the same camera path. These changes are confined to map rendering and interaction; no housing inputs, SUMO outputs, traffic metrics, research records or vehicle trajectories were changed.

## Browser measurements

Measurements use the same standalone release from `origin/main` before changes and the new standalone artifact after changes. Both were measured in Chromium 151.0.7922.34 at 1440×900 in the cloud container. The navigation benchmark records browser animation-frame intervals during sustained interactions as well as renderer draw cost. Frame samples are not a hardware-independent performance guarantee.

| Housing interaction | Before: frame p95 / >24 ms samples | After: frame p95 / >24 ms samples | After static base rebuilds |
| --- | ---: | ---: | ---: |
| Continuous drag | 50.0 ms / 79 of 194 | 16.7 ms / 1 of 108 | 0 |
| Rapid zoom in | 50.0 ms / 55 of 109 | 16.8 ms / 1 of 105 | 1 after gesture settled |
| Alternating zoom direction | 50.0 ms / 89 of 109 | 16.8 ms / 1 of 108 | 1 after gesture settled |

After change, median map draw work during those interactions was 0.2–0.35 ms; the measured housing drag draw p95 was 1.0 ms. Before the change, draw p95 ranged from 37.4 to 57.3 ms. Housing-only after measurements at 390×844 had 16.7 ms drag frame p95, no drag samples over 24 ms, and 16.8 ms p95 for both zoom tests (three and two samples over 24 ms respectively). This is Chromium in a cloud environment, not a MacBook or an iPhone benchmark.

The complete after benchmark also measured Traffic Impact, paused with vehicles hidden (16.8 ms frame p95, zero long samples), and paused with vehicles visible (16.7 ms p95, one long sample). Side-by-Side and Before/After Slider navigation each measured 16.7–16.8 ms p95 and one or zero samples over 24 ms. Active playback with vehicles enabled measured 16.7 ms p95 and one sample over 24 ms. That run contained a 500 ms maximum frame outlier during a settled full-detail base rebuild; comparison-mode setup also included a 666.7 ms maximum sample while maps initialized. Those one-off rebuild/setup spikes remain a limitation; steady camera interaction was at the browser's 60 Hz frame interval. No vehicle frame or SUMO clock logic was changed.

Initial Housing load in the benchmark was 1,274 ms before and 1,562 ms after (single samples). The after map retains additional index and canvas memory: Chromium reported 68 MB after GC before and 97 MB after GC after, using `performance.memory`. This is browser JavaScript heap, not total process memory, and the measurements include map interaction state. The hosted edition loads the atlas first and defers scenario files until Traffic is opened.

The benchmark data is retained in `dist/map-navigation-before.json`, `dist/map-navigation-after.json`, `dist/map-navigation-mobile.json`, and `dist/map-navigation-full.json`; the reproducible Playwright runner is `tests/benchmark_navigation.py`.

## Verification and limits

The standalone `file://` Chromium suite passed at 1280×800, 1366×768, 1440×900, 1920×1080, 390×844 and 844×390 with external HTTP(S) requests blocked. It covers project search/details, pan, zoom anchoring, rapid alternating wheel input, housing markers, traffic playback, hidden-vehicle behavior, and comparison camera alignment. The hosted edition passed focused Chromium tests at 1440×900, 390×844 and 844×390, including lazy scenario loading and all three comparison modes, with no page errors. Map screenshots from the rendered standalone build are retained under `dist/` when generated locally.

Linux WebKit/Safari verification could not be run in this container because the available Playwright WebKit runtime lacks `libGLESv2.so.2`; no claim of testing macOS Safari is made. The full-detail base canvas may still cause an occasional long frame when a new regional view must be rasterized, particularly during comparison-map initialization. The measured steady navigation improvements do not remove that cold/settled rebuild cost.
