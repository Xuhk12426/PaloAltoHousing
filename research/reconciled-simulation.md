# Reconciled housing and revised relocation

The release adds a matched morning experiment alongside the previously published cases. The older release is archived in Git at 63b6b83481fe82a12d3cd66f072d441525bf465e. Its housing atlas, road data, scenarios, and paired-trip study remain reproducible. The new experiment does not produce a revised evening forecast.

## Housing evidence

The City dashboard reports an active gross-unit total and uses a different accounting scope from the simulated net additions. The archived conservative case retains 2,368 net homes at 18 sites. The reconciled morning case adds 1,357 modeled net homes at ten identified sites, yielding 3,725 across 28 sites. Its inventory range is 3,214–3,756, obtained by combining the documented alternate scope and replacement assumptions in [the site-by-site reconciliation](reconciled-housing.json). This range is a planning sensitivity, not a statistical interval or official pipeline range. The central case uses two existing gross-as-net high assumptions (463 homes combined) while the low inventory bound excludes them. The transport sensitivity runs hold housing inventory at the central estimate.

The 156 California Avenue staff report identifies the current site uses as grocery and parking. The revised 390-home filing is counted once. A 382-home alternative is accounted for only in the lower bound. The tentative and demolition maps for 3606 and 3781 El Camino Real show residential and commercial structures but no dwelling tally. The 5–40 replacement allowance at each spans several residential frontages with small multiunit structures possible. The central deduction is 20 at each site. This is a deliberately wide estimated allowance, without a verified parcel-level dwelling count. The site audit records sources, superseded versions and why other records are held. Earlier files already excluded completed homes and preliminary concepts. Preserve those exclusions where current formal activity and unique net additions cannot be substantiated. The evidence does not warrant adding unnamed sites to make a 4,000-home scenario.

## Work and non-work travel

The previous implementation gave home movers the Palo Alto workplace share of the entire modeled region outside the city, 4.56%. Its 2,368-home run therefore reassigned 10 of 222 work vehicle trips to Palo Alto job holders. The other 212 preserved workplaces elsewhere, even where the move would lengthen travel. It also reassigned both ends of linked synthetic non-work trips to project-adjacent streets, based on no evidence of a new local destination.

The central case draws eligible existing regional workers who currently live outside Palo Alto. It prefers job access improvements based on change in straight-line distance from the prior home tract representative point to the workplace versus the new project site. A probabilistic weight multiplies access preference by a soft earnings proxy. The access weight is exp(0.8 × distance savings in units of 10 km, with the unweighted term bounded between −3 and 3). The low and high access cases use 0.35 and 1.4. These are scenario coefficients, not population estimates from a fitted relocation survey. Each vehicle cohort is selected no more than once. All central case movers retain their workplace, departure, and modeled mode. The central case reassigns 72 trips with Palo Alto workplaces and 278 with other workplaces. The central 20.6% local-job share can be compared with the LODES contextual figure of 16.3% of Palo Alto residents’ job links within the city (4,832 local and 24,867 outbound). The modeled group represents selected movers and is distinct from all city residents. Fifty-five individual work-proxy assignments lengthen the straight-line commute. The relative accessibility calculation includes jobs in other cities and allows some longer trips, as can happen in households with multiple workers or other reasons for choosing a home.

The project’s affordable-unit share determines the approximate share of restricted mover slots. LODES 2024 earnings tiers at each destination, aggregated from California home–work links with both endpoints in the model region, provide soft weights for lower earnings in restricted slots and higher earnings in market-rate slots. Some market choices remain possible at every earnings level. The 2020–2024 ACS estimates Palo Alto median gross rent at $3,484 per month, consistent with using affordability as a constraint. Job earnings do not identify household income, combined earnings, affordable program eligibility, assets, tenure or a household’s actual prior housing costs. This is an earnings proxy rather than a calibrated housing-choice model. The analysis could not independently estimate realized prices at the new sites or estimate income and employment jointly for households. Central case non-work trips retain their synthetic destinations and departure times. No separate discretionary-trip or site-specific commercial trip generation is introduced without observed purpose and demand evidence.

### Household-to-vehicle accounting

| Stage | Earlier conservative case | Reconciled morning case |
| --- | ---: | ---: |
| Net homes | 2,368 | 3,725 |
| Occupied at 95% | 2,250 | 3,539 |
| Residents at 2.35 per occupied home | 5,287 | 8,316 |
| Workers at 1.20 per home | 2,700 | 4,246 |
| Onsite workers at 70% attendance, approximate | 1,890 | 2,972 |
| Auto travelers at 70% of onsite workers, approximate | 1,323 | 2,080 |
| One-way commute vehicles at 1.13 people/vehicle, approximate | 1,171 | 1,841 |
| Represented work vehicles across schedule at 19% participation | 222 | 350 |
| Work trips scheduled in 6:30–8:30 AM reporting window | 193 | 306 |
| Linked background trips redirected | 26 | 41 |
| Total scheduled regional vehicles | 177,811 | 177,811 |

All factors are applied once before sampling represented car trips. The model schedules some vehicles before 6:30 AM and stops generating trips at 8:10 AM, so the entire 19% conversion and the two-hour reported departure cohort are different. The 19% participation and triangular departures are retained assumptions with no calibrated local household time-of-day profile. The full demand and exact work destinations of the earlier baseline are frozen. The high sensitivity shifts a 15% chance of switching away from a car only for selected shorter commutes up to 3 km. It removes those represented car trips only. Alternative transport is an assumed substitution and is not simulated. Vehicle IDs may be renumbered after removal. The paired SUMO configuration and seed are retained and this alternative differs jointly in access strength and mode. Population growth is outside the fixed-population traffic simulation. As a separate scale check, if 20% of the represented households were new to the region, the same fractions imply roughly 70 newly scheduled work vehicles, before any locally calibrated non-work or mode adjustments. This arithmetic is not a simulated result.

## Network, signal and traffic evidence

The central and sensitivity cases reuse the existing expanded network, route-cache fingerprint, 177,811-row morning demand, frozen gateway mapping, 6:30–8:30 AM measurement window, seed 367, and SUMO 1.29.0 settings. The simulator retains limited mesoscopic junction behavior, with the optional green-split traffic-light penalty set to zero. The previously paired signal diagnostic changed only that penalty. Unfinished trips fell from 83,885 at 1 to 32,557 at 0, never-inserted demand from 8,000 to 3,633, and teleports from 1,379 to 464. SUMO reported 15,644 warnings about potential incorrect short-edge flow reductions with the nonzero setting. This justifies rejecting that particular artifact for the released configuration. It does not establish defensible signal timing, capacity or queue spillback throughout the region.

The new [Caltrans screenline audit](diagnostics/reconciled-caltrans-audit.json) uses official postmile geometry and the actual recorded observation hour, plus location, route and direction. At northbound US 101 Santa Clara County PM 48.103, the October 2022 Wednesday 7:00 AM observation recorded 6,230 crossings. The corresponding modeled hour on a nearby directional mainline edge has 6,157 entries, 1.2% fewer. The sensor’s relation to any separately mapped lanes and ramps remains uncertain. Other candidate locations either did not yield a dependable named directional link (SR 237 PM 9.335), or their observed hour extended beyond the model window (SR 84 PM 21.537 west of the bridge). This is a limited independent check at one screenline and does not validate representative weekday speeds, interchange performance, or regional capacities. VTA monitoring provides qualitative evidence of congested sections of US 101 and SR 237 but uses different sites and a different time/aggregation metric. Preserve the baseline, with no detector-based fitting. See [earlier signal diagnostics](methodology.md) for the locations and comparison. Do not infer a causal effect from single-seed differences.

## Reproduce

~~~sh
source .venv/bin/activate
python tools/prepare_relocation_evidence.py
python tests/test_reconciled_demand.py
python tools/audit_caltrans_postmiles.py
python tools/run_reconciled.py central low high
python tools/prepare_resident_insights.py
python tools/build_standalone.py
python tools/build_hosted.py
~~~

The expanded archive restores exact network, demand and route pairs. The main and auxiliary LODES files and ACS and Caltrans sources are in the dataset manifest. The correction runner writes a new playback case and leaves prior playback files untouched. The lower and higher sensitivity runs require no FCD recording. Use identical build inputs to compare results.
