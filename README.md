# Palo Alto Housing

An offline development atlas and regional SUMO scenario viewer for an Ethnic Studies assignment.

Open **dist/PaloAltoHousing.html** directly in a recent desktop browser. Housing Map is the first view. Every core asset, including the road network and vehicle playback, is embedded. The reference links open the original records when a connection is available.

## Research scope

The atlas combines Palo Alto’s November 2026 multifamily dashboard, public planning project map, individual applications and approved plans, Annual Progress Reports, the certified Housing Element, and City GIS. The dashboard reports 3,951 active units and 338 construction-complete units. The atlas matches 3,502 active units, or 88.6% of the dashboard total. The broader calendar-year APRs for 2023–2025 record 4,119 proposed homes in applications and 503 units issued occupancy certificates. These are separate milestone counts and use a different scope.

The model uses 2024 California LODES job links, Census block geography, ACS context, OSM roads and Eclipse SUMO. The baseline uses estimated onsite attendance, auto occupancy and peak-period participation. The model locates selected net housing additions at their actual project addresses. It redirects eligible existing commute trips and adds trips for other households. The model is an educational comparison and has no observed detector calibration.

## Source layout

| Location | Contents |
| --- | --- |
| `research/project_review.tsv` | Reviewed housing record values and decisions |
| `research/sources.json` | Original source links, coverage, terms and limitations |
| `research/dataset_manifest.json` | Cached input URLs, retrieval dates and checksums |
| `research/*diagnostic.json` | Geographic checks on queued demand |
| `data/geography/osm-roads.xml.gz` | Exact scoped OpenStreetMap input used for conversion |
| `data/processed` | Census zone links, city inventory, geographic vectors, and per-run playback and summaries |
| `simulation/config.json` | Simulation windows, seed and demographic assumptions |
| `simulation/gateways.json` | Road-reference-matched regional gateway anchors |
| `tools/` | Acquisition, preparation, SUMO generation, binary export and validation |
| `web/` | Standalone viewer source |
| `tests/verify_offline.py` | Filesystem, offline and interaction verification |

## Build from the supplied processed files

Python 3.12 was used. The export itself uses the standard library and does not need external access.

```sh
python3 tools/build_standalone.py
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
python tools/build_standalone.py
```

City pages and downloads can change after the snapshot. Use the preserved processed records and input checksums to reproduce this release. The run command skips existing processed checkpoint files. The released gateway method matches OSM road-reference numbers. The earlier proximity-only pilot is documented in the queue audit. Pass `--evening` to reverse commute direction and generate a separate period. Route caching reuses verified shortest routes for identical origin and destination edges.

`simulation/work` stores temporary netconvert outputs, routes, edge snapshots and SUMO trip/FCD XML. The compressed results in `data/processed` are the build inputs. RAM grows with simultaneous routers and SUMO runs. On the Cloud instance with two CPU cores of quota, at most two regional runs were active at once.

## License and data access

OpenStreetMap roads © OpenStreetMap contributors. The [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) applies to the supplied road input and derived road geometry. [Eclipse SUMO](https://sumo.dlr.de/docs/) is distributed under the Eclipse Public License 2.0 and applicable upstream alternative terms. This project embeds simulation output. The source manifest links to the original public records and data resources. Architectural materials are linked to their source documents.

## Browser checks

The Playwright check copies the final HTML to a fresh temporary directory. It disables network access and tests the actual `file://` document. The desktop Chromium installation on this Cloud image applied a policy that blocked local file navigation. The Playwright Chrome Headless Shell test runtime was used on Linux. Browser setup is separate from the delivered HTML. Linux WebKit’s offline-emulation flag prevented local filesystem navigation in a minimal test. The WebKit suite blocks all HTTP(S) requests by interception before navigating to the local file.

```sh
PLAYWRIGHT_BROWSERS_PATH="$PWD/.browsers" python3 tests/verify_offline.py
```

## GitHub Pages

The Pages workflow publishes the committed `dist/PaloAltoHousing.html` byte for byte as both `index.html` and `PaloAltoHousing.html`. Publishing uses the existing export and requires no simulation or build tooling.
