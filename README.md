**[Open the live website](https://xuhk12426.github.io/PaloAltoHousing/)**

# Palo Alto Housing & Traffic Atlas

A public guide to Palo Alto housing development and its possible effects on Bay Area commutes. The Overview presents directional road measurements, connected modeled road paths, paired morning trips and trade-offs across housing cases. The Housing and Traffic maps preserve the underlying research and simulation.

The public edition is the hosted multi-file site in `dist/site/`. It defers geometry until a map opens and downloads simulation data only when the Traffic map is opened; vehicle positions load in five-minute chunks as playback advances. The nine hosted scenarios uniformly record 15% of simulated vehicles every five seconds. A historical standalone artifact and its build script remain in Git history for reproducibility, but the site no longer links or deploys an offline edition.

The traffic controls include a persistent **Show vehicles** preference. Turning it off leaves SUMO road congestion colors, playback, statistics, and comparison maps active while skipping trajectory downloads and decoding. The same setting applies to both comparison views and is stored locally by the browser.

**Traffic Impact** compares directional road segments over the current 15-minute interval or the whole modeled peak. The 1, 3 and 5 mph presets control highlighting for speed, percentage speed and estimated segment time. Volume uses directional entry counts and its own coverage rule. The map legend identifies the color and width caps. The ranked lists compare fixed directional corridor sections. These are modeled differences with no statistical significance test.

For the reconciled morning case, matched SUMO seed diagnostics de-emphasize the 18 of 23 targeted links flagged as unstable or very short and low-exposure, including the 234 m San Mateo link whose change reverses from −43.30 mph to +9.30 mph across seeds. Original production measurements remain available in selected road details and **Advanced Options → Raw results**. Traffic Impact defaults to **Improvements only** as a map filter; that filter does not alter regional statistics, raw results or underlying measurements. Road-label priority combines estimated segment travel-time impact, observed vehicle exposure, segment length, road class and neighboring-link consistency. Most roads are not covered by paired seeds. See [the default map reliability and label method](research/methodology.md#default-traffic-impact-map-emphasis).

## Research scope

The atlas combines Palo Alto’s November 2026 multifamily dashboard, public planning project map, individual applications and approved plans, Annual Progress Reports, the certified Housing Element, and City GIS. The dashboard reports 3,951 active units and 338 construction-complete units. The atlas matches 3,502 active units, or 88.6% of the dashboard total. The broader calendar-year APRs for 2023–2025 record 4,119 proposed homes in applications and 503 units issued occupancy certificates. These are separate milestone counts and use a different scope.

The model uses 2024 California LODES job links, Census block geography, ACS context, OSM roads and Eclipse SUMO. The baseline uses estimated onsite attendance, auto occupancy and peak-period participation. The model locates selected net housing additions at their actual project addresses. The expanded release redirects selected existing work and non-work trips with fixed regional scheduled demand. The model is an educational comparison and has no observed detector calibration.

## Targeted regional road diagnostics

December 2026 reruns inspected six reported locations, ran four matched full-network baseline/future diagnostics over two SUMO seeds plus a fifth future-only original-lane control, and compared 67 local directional links. These labeled diagnostics do not replace the published simulation. The 6 m East Trimble link shows a large difference with very low baseline vehicle exposure; Donohoe and Lean edge impacts reverse across tested seeds. Full findings, trip insertion counts, exposures, limitations and reproduction scripts are in [the diagnostic report](research/diagnostics/local-traffic-reruns.md) and [numeric data](research/diagnostics/local-traffic-reruns.json). The candidate East Trimble lane correction changes local modeled speeds but was not merged into the site’s production scenario.

## Source layout

| Location | Contents |
| --- | --- |
| `research/project_review.tsv` | Reviewed housing record values and decisions |
| `research/housing_eligibility_audit.tsv` | Eligibility and bounded net-addition review for all atlas sites |
| `research/sources.json` | Original source links, coverage, terms and limitations |
| `research/dataset_manifest.json` | Cached input URLs, retrieval dates and checksums |
| `research/*diagnostic.json` | Geographic checks on queued demand |
| `data/geography/osm-roads.xml.gz` | Exact scoped OpenStreetMap input used for conversion |
| `data/processed` | Census zone links, city inventory, geographic vectors, and per-run playback and summaries |
| `simulation/config.json` | Simulation windows, seed and demographic assumptions |
| `simulation/gateways.json` | Road-reference-matched regional gateway anchors |
| `tools/` | Acquisition, preparation, SUMO generation, binary export and validation |
| `data/processed/playback/` | Versioned binary position chunks and per-scenario full metric summaries |
| `web/` | Hosted viewer source |
| `tests/verify_hosted.py` | Hosted assets and scenario verification |

## Build from the supplied processed files

Python 3.12 was used. The export itself uses the standard library and does not need external access.

```sh
python3 tools/build_hosted.py
```

After new SUMO runs, package their position files before building the hosted edition:

```sh
python3 tools/package_simulation_data.py --all
```

## Rebuild the research and simulations

On Debian Linux, provide Python 3.12, GDAL's `ogr2ogr`, standard shell tools and a connection to the public agency and OpenStreetMap endpoints in the manifest. The Cloud project used a user-owned environment. The setup script installs the pinned Python/SUMO tools and Playwright Chromium.

```sh
tools/setup_environment.sh
source .venv/bin/activate
mkdir -p data/cache
gzip -dc data/geography/osm-roads.xml.gz > data/cache/roads-fr.osm
python tools/acquire_data.py
python tools/acquire_projects.py
python tools/acquire_dashboard.py
python tools/prepare_dashboard.py
python tools/acquire_dashboard_addresses.py
python tools/acquire_sites.py
python tools/prepare_housing.py
python tools/prepare_context.py
python tools/prepare_network.py --smoke
python tools/run_simulations.py --smoke
python tools/prepare_network.py
python tools/prepare_commutes.py
python tools/run_simulations.py --matched-gateways 0 100 25 50 75
python tools/run_simulations.py --matched-gateways --evening 0 100
python tools/prepare_corridors.py
python tools/validate_data.py
python tools/build_manifest.py
python tools/build_hosted.py
```

City pages and downloads can change after the snapshot. Use the preserved processed records and input checksums to reproduce this release. The run command skips existing processed checkpoint files. The released gateway method matches OSM road-reference numbers. The earlier proximity-only pilot is documented in the queue audit. Pass `--evening` to reverse commute direction and generate a separate period. Route caching reuses verified shortest routes for identical origin and destination edges.

`simulation/work` stores temporary netconvert outputs, routes, edge snapshots and SUMO trip/FCD XML. The compressed results in `data/processed` are the build inputs. RAM grows with simultaneous routers and SUMO runs. On the Cloud instance with two CPU cores of quota, at most two regional runs were active at once.

## License and data access

OpenStreetMap roads © OpenStreetMap contributors. The [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) applies to the supplied road input and derived road geometry. [Eclipse SUMO](https://sumo.dlr.de/docs/) is distributed under the Eclipse Public License 2.0 and applicable upstream alternative terms. This project embeds simulation output. The source manifest links to the original public records and data resources. Architectural materials are linked to their source documents.

## Browser checks

The current hosted interaction check is `tests/verify_hosted_experience.py`. It exercises the Overview route and commute defaults, map filters, traffic-data invariance and layout at desktop and mobile sizes in Chromium. WebKit/Safari could not be tested in this Linux runtime because its Playwright browser dependencies (GTK 4 and related libraries) are unavailable; this does not represent a macOS Safari test.

```sh
python3 tests/verify_hosted.py
python3 tests/verify_hosted_experience.py
```

## GitHub Pages

The Pages workflow rebuilds and publishes only the hosted site from source and committed processed playback chunks. It does not run SUMO or package the historical standalone HTML; deployment stages files from `dist/site/` only.

### Household demand and road section comparisons

Traffic offers Traffic Impact, Side-by-Side and Before/After Slider views. Traffic Impact defaults to **Improvements only**; switch to Deteriorations only or All changes to change map emphasis. Regional metrics and the road measurements do not change with this filter. Select a corridor to see directional SUMO edge counts, speed, estimated segment travel time and comparable time bins. The Overview also compares morning work trips specifically to Palo Alto against the reconciled scenario, with a relocated-worker subset as an alternative.

Reproduce the estimates with `python3 tools/household_demand.py` and run their accounting checks with `python3 tests/test_household_demand.py`. See [methodology](research/methodology.md) for source definitions and uncertainty.

The website opens to the Overview. Its resident comparisons and limitations are documented in [analysis methods](research/resident-analysis.md). Select **Housing** to open the atlas. Use **Find a project** to search or apply additional filters. Traffic opens to speed change in mph with vehicle markers off for new visitors. **Advanced Options** holds extra display and scenario settings, **Details** holds numerical comparisons, and **About** contains sources, methods and limitations. The hosted verification workflow checks the build and scenario assets before publication.

### Regional area-to-area route comparison

The Overview's **Compare a road stretch** section offers 32 named modeled area reference points, separate start/end search, a swap control, available preferred-road paths, network distance and map highlighting. The default example compares Downtown San José to Downtown Sunnyvale. Its 8.67-mile measured stretch is 1.76 minutes faster in the reconciled case, with 77.2% path-distance coverage; it is labeled as an example, not a representative regional effect or full trip ETA. Paths use connected passenger-legal roads and remain fixed across the scenario comparison. Common routes lack measurements on every link, so unavailable sections are not extrapolated. The directory is lazy-loaded when opened. See [route measurement and coverage rules](research/resident-analysis.md).

### Reported morning edge changes

The selected-road labels reported by residents reproduce from retained SUMO edge measurements. The audit distinguishes very short-link or temporary speed waves from the sustained modeled Donohoe/US 101 queue and documents missing posted-speed tags, a lane-count conversion discrepancy, and static crossing/ramp-meter signal programs. These are model limitations, not detector-validated explanations. See the [targeted road-change audit](research/diagnostics/reported-road-changes.md) and regenerate its data with `python3 tools/audit_reported_road_changes.py`. It reads archived outputs and does not run SUMO.

### Reconciled housing and traffic audit

The morning selector includes the reconciled 3,725-net-home case at 28 actual sites. The earlier 2,368-home comparison and all previously published simulation outputs remain available. The updated simulation conserves regional population and shifts selected household-related trip origins by job proximity and earnings proxies, using the same morning network and background demand. See the [site-by-site reconciliation](research/reconciled-housing.json), [traffic evidence and methods](research/reconciled-simulation.md), and [paired trip results](research/diagnostics/reconciled-paired-trips.json).
