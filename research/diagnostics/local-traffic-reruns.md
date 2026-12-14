# Targeted regional traffic reruns

**Classification:** diagnostic only; the published production scenarios remain unchanged.

## Matched full-network runs

The four paired runs used the full retained regional network, the full 177,811-trip schedule, SUMO 1.29 mesoscopic mode, seeds 367/368, the production traffic-light penalty of 0, and a targeted 67-edge measurement list. A fifth future-only run used the original lane setting as a same-seed control. No vehicle trajectories were recorded. The only candidate network edit marked the fifth converted passenger lane on East Trimble edge `1424937048` as bicycle-only, consistent with the OSM `cycleway:right=lane` tag.

| Run | Inserted | Never inserted | Arrived | Unfinished of scheduled | Teleports | Mean trip time (s) |
|---|---:|---:|---:|---:|---:|---:|
| baseline-seed367 | 174,141 | 3,670 (2.06%) | 141,370 | 36,441 | 459 | 1304.4 |
| baseline-seed368 | 174,462 | 3,349 (1.88%) | 142,505 | 35,306 | 324 | 1323.2 |
| future-3725-seed367 | 174,183 | 3,628 (2.04%) | 141,477 | 36,334 | 433 | 1307.8 |
| future-3725-seed368 | 174,370 | 3,441 (1.94%) | 142,012 | 35,799 | 361 | 1315.3 |
| future-3725-original-lane-seed367 | 174,205 | 3,606 (2.03%) | 141,492 | 36,319 | 424 | 1311.0 |

The final summary snapshot was at simulation second 9,840 of a 9,900-second run, after all scheduled departures had loaded; unfinished means scheduled minus arrived at that snapshot. These diagnostic run totals are close to the corresponding published totals, but do not validate individual road behavior.

## Link measurements

Peak measurements aggregate SUMO `sampledSeconds` exposure across the same 06:30–08:30 simulation window. Speeds are exposure-weighted. Published values come from retained packed production edge data; rerun values come directly from SUMO edgeData. The original-lane control uses the same future route file, seed 367 and SUMO settings as the corrected-lane run. The two diagnostic seeds are shown separately; production release statistics remain the official site results.

| Location / SUMO edge | Length | Published baseline → 3,725-home (mph) | Corrected lane: seed 367 baseline → future (mph) | Corrected lane: seed 368 baseline → future (mph) | Original-lane future seed 367 (mph) | Lane effect, corrected − original (mph) |
|---|---:|---:|---:|---:|---:|---:|
| East Trimble Road · short 6 m link (`1424937048`) | 6 m | 61.58 → 2.21 (-59.37) | 61.59 → 3.75 (-57.84) | 61.41 → 5.17 (-56.24) | 2.23 | +1.52 |
| East Trimble Road · queue approach (`416196796#0`) | 62 m | 11.91 → 2.65 (-9.26) | 11.94 → 3.01 (-8.93) | 51.90 → 3.14 (-48.76) | 2.66 | +0.35 |
| East Trimble Road · posted 45 mph segment (`933889695#1`) | 188 m | 42.25 → 20.64 (-21.61) | 42.25 → 8.85 (-33.40) | 42.70 → 7.36 (-35.34) | 20.64 | -11.79 |
| Junction Avenue near East Trimble (`-554270447#2`) | 596 m | 21.84 → 17.39 (-4.45) | 21.85 → 17.39 (-4.46) | 19.62 → 18.76 (-0.86) | 17.39 | +0.00 |
| East Trimble approach segment (`933889695#1-AddedOffRampEdge`) | 94 m | 8.25 → 3.20 (-5.05) | 8.26 → 2.87 (-5.39) | 42.89 → 2.65 (-40.24) | 3.21 | -0.34 |
| Lakeshore Drive (`90446347#4`) | 83 m | 22.40 → 13.32 (-9.08) | 22.41 → 13.96 (-8.45) | 15.71 → 21.38 (+5.67) | 13.33 | +0.63 |
| Unnamed Mountain View interchange link (`8927566`) | 233 m | 47.83 → 35.94 (-11.89) | 47.83 → 47.96 (+0.13) | 47.95 → 48.07 (+0.12) | 35.95 | +12.01 |
| US 101 link adjoining the Mountain View interchange segment (`394368089`) | 330 m | 11.23 → 9.45 (-1.78) | 11.24 → 10.80 (-0.44) | 10.01 → 11.38 (+1.37) | 9.45 | +1.35 |
| Donohoe Street (`-28617701`) | 32 m | 48.46 → 2.26 (-46.20) | 48.47 → 2.25 (-46.22) | 48.63 → 48.68 (+0.05) | 2.25 | +0.00 |
| Donohoe adjacent ramp (`1054626559`) | 209 m | 36.86 → 1.68 (-35.18) | 36.86 → 1.68 (-35.18) | 38.28 → 38.82 (+0.54) | 1.67 | +0.01 |
| Chestnut Street (`396714871`) | 13 m | 49.08 → 23.40 (-25.68) | 49.07 → 22.93 (-26.14) | 48.86 → 48.86 (+0.00) | 23.40 | -0.47 |
| Chestnut Street · upstream segment (`396714870`) | 26 m | 45.92 → 36.10 (-9.82) | 45.92 → 35.83 (-10.09) | 45.05 → 45.48 (+0.43) | 36.10 | -0.27 |
| Chestnut Street · downstream segment (`1079304607`) | 40 m | 34.57 → 11.83 (-22.74) | 34.57 → 11.51 (-23.06) | 20.92 → 48.86 (+27.94) | 11.85 | -0.34 |
| SR 84 approach near Chestnut Street (`394461205`) | 88 m | 34.44 → 25.35 (-9.09) | 34.43 → 25.33 (-9.10) | 34.75 → 34.77 (+0.02) | 25.38 | -0.05 |
| SR 84 short downstream segment (`417324874#1`) | 7 m | 33.87 → 5.72 (-28.15) | 33.91 → 5.74 (-28.17) | 5.13 → 34.45 (+29.32) | 5.76 | -0.02 |
| Main Street (`-655290901#1`) | 83 m | 23.73 → 13.67 (-10.06) | 23.73 → 13.53 (-10.20) | 18.77 → 18.57 (-0.20) | 13.68 | -0.15 |
| Main Street · severe existing queue upstream (`-573865587#0`) | 78 m | 6.22 → 7.14 (+0.92) | 6.23 → 7.05 (+0.82) | 10.66 → 15.42 (+4.76) | 7.14 | -0.09 |
| Parallel connection · severe existing queue (`655290901#1`) | 83 m | 0.96 → 0.98 (+0.02) | 0.95 → 0.97 (+0.02) | 1.12 → 0.95 (-0.17) | 0.98 | -0.01 |
| Main Street · next segment (`-655290901#0`) | 80 m | 46.58 → 46.95 (+0.37) | 46.58 → 47.04 (+0.46) | 46.53 → 47.01 (+0.48) | 46.96 | +0.08 |
| SR 84 nearby Main Street connection (`394465020`) | 32 m | 34.46 → 27.08 (-7.38) | 34.46 → 26.94 (-7.52) | 34.45 → 21.36 (-13.09) | 27.13 | -0.19 |
| Lean Avenue (`-393691880#2`) | 48 m | 49.24 → 8.05 (-41.19) | 49.24 → 11.37 (-37.87) | 7.06 → 49.53 (+42.47) | 8.02 | +3.35 |
| Lean Avenue west-side connection (`393658327`) | 350 m | 47.19 → 13.22 (-33.97) | 47.19 → 13.17 (-34.02) | 43.58 → 44.42 (+0.84) | 13.21 | -0.04 |

## Findings and limits

- The East Trimble 6 m link still shows about a 56–58 mph baseline/future difference in both rerun seeds after correction. Baseline exposure is only 392–394 vehicle-seconds over two hours versus 4,663–6,412 seconds in the future. This is low-exposure on a very short link, so it is not a reliable estimate of a traveler’s speed change. The adjacent 188 m link remains slow in both future runs, indicating that a queue persists on the approach.
- Several large changes are seed-sensitive: Donohoe Street changes by −46.22 mph in seed 367 but +0.05 mph in seed 368; Lean Avenue changes by −37.87 mph versus +42.47 mph. These edge impacts are not robust to the two tested seeds.
- The East Trimble permission correction is verified as the sole top-level change in the candidate SUMO network. An original-lane control used the same future routes, seed and configuration; it isolates the effect of this lane edit on measured links. On the 188 m East Trimble segment, future speed is 8.85 mph with corrected lane permission versus 20.64 mph in the original-lane control (−11.79 mph). The correction therefore reduces modeled capacity on this local approach in this run; it does not remove the queue. Network-wide summaries are close, but no full regional set of edge outputs was collected for a regional correction claim. The candidate was not promoted into public production outputs.
- Cropped boundary-replay subnetworks failed to preserve important full-context queue behavior, so their results are excluded from housing-impact interpretation. Full-network-context measurements are used for the comparison above.
- OSM has no posted speed limits for some reviewed local streets; the inherited 80 km/h conversion default is not an observed limit. Retained data did not contain authoritative local posted-speed or signal/ramp-meter timing plans. These were not guessed.
- No matched real-world detector data was found for the exact reviewed links and time interval. These are educational model diagnostics, not calibration or significance testing.
- Details and full numeric records: `research/diagnostics/local-traffic-reruns.json`. Reproduction uses the ignored retained inputs under `simulation/work/local-diagnostics`; no simulations are silently merged into public playback.
