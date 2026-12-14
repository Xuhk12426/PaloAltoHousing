# Reproduction of reported morning speed changes

**Comparison:** retained SUMO morning baseline (`am-0`) versus the reconciled 3,725-net-home case (`am-reconciled-100`), 6:30–8:30 AM. It contains eight 15-minute edge-data bins. Speeds below are vehicle-second-weighted SUMO edge speeds; segment-time change is length divided by each peak mean speed. These are outputs of a single modeled pair, not observed street speeds or statistically significant effects.

The reported labels reproduce from the retained packed SUMO values. The source contains eight intervals; the rendering layer's peak aggregation and unit conversion are consistent. The numerical labels were not fabricated by the renderer. However, the map's location/time presentation can cause a peak-wide value to be seen while the playback clock is positioned at a particular minute.

| Location / directional edge | Length | Peak speed, baseline → future | Change | Implied single-link time change | Reading |
|---|---:|---:|---:|---:|---|
| East Trimble, idx 70391 | 5.75 m | 61.58 → 2.21 mph | −59.38 mph | +5.86 s | Only three bins collapse; extremely short segment. Connected 62 m and 188 m approaches also slow, so a modeled queue exists beyond the tiny link. |
| East Trimble, idx 95663 | 62 m | 11.92 → 2.65 mph | −9.27 mph | +40.71 s | Connected approach link; future vehicle-seconds rise materially. |
| East Trimble, idx 163806 | 188 m | 42.25 → 20.64 mph | −21.61 mph | +10.42 s | OSM explicitly tags 45 mph; entries remain nearly unchanged while exposure rises. |
| Junction Avenue near East Trimble, idx 21510 | 596 m | reproduced in JSON | −4.45 mph | +15.64 s | Longer nearby road, but no detector match. |
| Lakeshore Drive, idx 162561 | 83 m | reproduced in JSON | −9.08 mph | +5.65 s | Short link; local speed reference is inferred. |
| Unnamed Mountain View connector, idx 137463 | 233 m | reproduced in JSON | −11.89 mph | +3.60 s | Connector link, not a named corridor measure. |
| US 101 near that connector, idx 88810 | 330 m | reproduced in JSON | −1.78 mph | +12.41 s | Mainline remains queued in the final bins in both scenarios. |
| Donohoe Street, idx 8766 | 32 m | 48.46 → 2.26 mph | −46.20 mph | +30.18 s | The future slowdown lasts through the final three bins; entries are 325 → 328 and exposure rises 483 → 10,447 vehicle-seconds. This is a sustained modeled queue, not a low-exposure calculation artifact. |
| US 101 northbound ramp adjacent to Donohoe, idx 64560 | 209 m | 36.86 → 1.68 mph | −35.19 mph | +266.24 s | Connected path reaches a five-lane US 101 mainline. Future exposure rises 4,501 → 90,637 vehicle-seconds; the segment is queued in the final bins. Queue origin and real-world validity are unverified. |
| Chestnut Street, idx 90366 | 13 m | 49.08 → 23.40 mph | −25.68 mph | +0.65 s | Future's 2.61 mph interval supplies 437 of 840 vehicle-seconds; other bins remain near 48–50 mph. Adjacent 40 m link also slows, while the next 126 m link is nearly unchanged. |
| SR 84 near Chestnut, idx 89352 | 88 m | 34.44 → 25.35 mph | −9.08 mph | +2.05 s | Located about 0.48 km from Chestnut; OSM carries signed 35 mph. A 7 m neighboring SR 84 fragment has a separate transient low-speed bin. |
| Main Street, idx 31835 | 83 m | 23.73 → 13.67 mph | −10.06 mph | +5.76 s | Embedded in a network queue: adjacent links are near standstill in both cases; the next Main segment is near 47 mph in both. |
| SR 84 near Main, idx 89364 | 32 m | reproduced in JSON | −7.38 mph | +0.57 s | About 0.51 km from Main; very short segment. |
| Lean Avenue, idx 11248 | 47.7 m | 49.24 → 8.05 mph | −41.19 mph | +11.16 s | Slowdown is concentrated in one bin; the immediate 15 m neighbor stays near 49 mph. SUMO applies a fixed 90-second vehicle signal to an OSM pedestrian crossing (80 s green, 5 s yellow, 5 s red); possible contributor, not confirmed cause. |
| Lean west-side ramp connection, idx 87673 | 350 m | 47.19 → 13.22 mph | −33.97 mph | +42.62 s | Slowdown occurs in two bins at an OSM-tagged ramp-meter signal; SUMO uses the same generic fixed 90-second program. Timing is unvalidated. |

The full machine-readable table includes exact SUMO IDs, interval speeds and exposures, counts, road reference speeds, and lane-permitted adjacency for 22 locations/connected links: [reported-road-change-audit.json](reported-road-change-audit.json).

## Confirmed model limitations and response

- The inspected Chestnut, Main, Lean and Donohoe OSM tertiary ways have no `maxspeed` tag. SUMO's converted 80 km/h reference is a default, not a verified posted limit. This affects speed-limit-relative colors and reference-based interpretation, but it does not change the raw simulated speed. No exact posted speed was available to support an edit.
- East Trimble OSM way 1424937048 declares five one-way lanes and a cycle lane; the converted 5.75 m SUMO edge has six passenger-permitted lanes. This is a confirmed conversion discrepancy. The longer connected queue segments indicate it cannot explain the whole queue. Altering it requires network rebuild and matched SUMO reruns; it was not silently patched without checking lane-to-turn connectivity and calibration evidence.
- The Donohoe chain is connected: Donohoe → two motorway-link ramp sections → US 101. The ramp and Donohoe slowdown are real outputs of the retained mesoscopic run; no available observed detector data establishes that its time, cause, or extent represents actual conditions.
- Static 90-second signal plans are used for the pedestrian crossing at Lean and the ramp-meter node west of Lean. The network does not contain observed signal timing. The single-seed, short-interval difference can reflect queue-wave timing. The 80/5/5 schedule is not independently validated.
- No matching detector observations were found for these individual road links. The simulations remain data-informed educational estimates, not calibrated forecasts. No simulation was rerun or changed as part of this label and route-directory correction; no unsupported capacity/signal edits were introduced.

## Reproduction

~~~sh
python tools/audit_reported_road_changes.py
~~~

The script reads archived, compressed SUMO edgeData and passenger-permitted network connections. It does not launch SUMO.
