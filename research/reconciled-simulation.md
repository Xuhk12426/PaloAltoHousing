# Reconciled housing and revised relocation

The release adds a matched morning experiment alongside the previously published cases. The older release is archived in Git at 63b6b83481fe82a12d3cd66f072d441525bf465e. Its housing atlas, road data, scenarios, and paired-trip study remain reproducible. The new experiment does not produce a revised evening forecast.

## Housing evidence

The City dashboard reports an active gross-unit total and uses a different accounting scope from the simulated net additions. The archived conservative case retains 2,368 net homes at 18 sites. The reconciled morning case adds 1,357 modeled net homes at ten identified sites, yielding 3,725 across 28 sites. Its inventory range is 3,214–3,756, obtained by combining the documented alternate scope and replacement assumptions in [the site-by-site reconciliation](reconciled-housing.json). This range is a planning sensitivity, not a statistical interval or official pipeline range. The central case uses two existing gross-as-net high assumptions (463 homes combined) while the low inventory bound excludes them. The transport sensitivity runs hold housing inventory at the central estimate.

The 156 California Avenue staff report identifies the current site uses as grocery and parking. The revised 390-home filing is counted once. A 382-home alternative is accounted for only in the lower bound. The tentative and demolition maps for 3606 and 3781 El Camino Real show residential and commercial structures but no dwelling tally. The 5–40 replacement allowance at each spans several residential frontages with small multiunit structures possible. The central deduction is 20 at each site. This is a deliberately wide estimated allowance, without a verified parcel-level dwelling count. The site audit records sources, superseded versions and why other records are held. Earlier files already excluded completed homes and preliminary concepts. Preserve those exclusions where current formal activity and unique net additions cannot be substantiated. The evidence does not warrant adding unnamed sites to make a 4,000-home scenario.

## Work and non-work travel

The previous implementation gave home movers the Palo Alto workplace share of the entire modeled region outside the city, 4.56%. Its 2,368-home run therefore reassigned 10 of 222 work vehicle trips to Palo Alto job holders. The other 212 preserved workplaces elsewhere, even where the move would lengthen travel. It also reassigned both ends of linked synthetic non-work trips to project-adjacent streets, based on no evidence of a new local destination.

The central case draws eligible existing regional workers who currently live outside Palo Alto. It prefers job access improvements based on change in straight-line distance from the prior home tract representative point to the workplace versus the new project site. A probabilistic weight multiplies access preference by a soft earnings proxy. The access weight is exp(0.8 × distance savings in units of 10 km, with the unweighted term bounded between −3 and 3). The low and high access cases use 0.35 and 1.4. These are scenario coefficients, not population estimates from a fitted relocation survey. Each vehicle cohort is selected no more than once. All central case movers retain their workplace, departure, and modeled mode. The central case reassigns 72 trips with Palo Alto workplaces and 278 with other workplaces. The central 20.6% local-job share can be compared with the LODES contextual figure of 16.3% of Palo Alto residents’ job links within the city (4,832 local and 24,867 outbound). The modeled group represents selected movers and is distinct from all city residents. Fifty-five individual work-proxy assignments lengthen the straight-line commute. The relative accessibility calculation includes jobs in other cities and allows some longer trips, as can happen in households with multiple workers or other reasons for choosing a home.

The project’s documented affordable-unit share determines the approximate share of restricted mover slots. Where a count is missing, no restricted slots are assigned in the simulation. LODES 2024 earnings tiers at each destination, aggregated from California home–work links with both endpoints in the model region, provide soft weights for lower earnings in restricted slots and higher earnings in market-rate slots. Some market choices remain possible at every earnings level. The 2020–2024 ACS estimates Palo Alto median gross rent at $3,484 per month, compared with $2,669 in San Jose and $2,244 in East Palo Alto. These differences are consistent with using affordability as a constraint. See the [ACS benchmarks](diagnostics/reconciled-acs-benchmarks.json). Job earnings do not identify household income, combined earnings, affordable program eligibility, assets, tenure or a household’s actual prior housing costs. This is an earnings proxy rather than a calibrated housing-choice model. The analysis could not independently estimate realized prices at the new sites or estimate income and employment jointly for households. Central case non-work trips retain their synthetic destinations and departure times. No separate discretionary-trip or site-specific commercial trip generation is introduced without observed purpose and demand evidence.

### Household-to-vehicle accounting

| Stage | Earlier conservative case | Reconciled morning case |
| --- | ---: | ---: |
| Net homes | 2,368 | 3,725 |
| Occupied at 95% | 2,250 | 3,539 |
| Residents at 2.35 per occupied home | 5,287 | 8,316 |
| Workers at 1.20 per occupied home | 2,700 | 4,246 |
| Onsite workers at 70% attendance, approximate | 1,890 | 2,972 |
| Auto travelers at 70% of onsite workers, approximate | 1,323 | 2,080 |
| One-way commute vehicles at 1.13 people/vehicle, approximate | 1,171 | 1,841 |
| Represented work vehicles across schedule at 19% participation | 222 | 350 |
| Work trips scheduled in 6:30–8:30 AM reporting window | 193 | 306 |
| Linked background trips redirected | 26 | 41 |
| Total scheduled regional vehicles | 177,811 | 177,811 |

All factors are applied once before sampling represented car trips. The model schedules some vehicles before 6:30 AM and stops generating trips at 8:10 AM, so the entire 19% conversion and the two-hour reported departure cohort are different. The 19% participation and triangular departures are retained in the main case to isolate the coverage and selection changes. ACS B08302 estimates 31.95% of Palo Alto workers who work outside the home depart during the generated 6:00–8:10 interval, approximating the short final bin as uniform. The same proportion is 37.71% in Santa Clara County. These are shares of all travel modes and commute destinations. They support a higher-participation sensitivity, equivalent to about 588 reassigned morning work vehicles at the same housing and mode factors. They do not support scaling all regional traffic to 31.95%, particularly where the baseline already exhibits concentrated gateway queues. The full demand and exact work destinations of the earlier baseline are frozen. Palo Alto’s ACS B08301 counts 15,734 auto travelers among 20,872 workers who work away from home (75.4%), and 4,042 who walk or bicycle (19.4%). The published carpool-size bins imply approximately 1.05 workers per commute vehicle, using 5.5 and 7 occupants for the top categories. These city resident estimates offer context for the retained broader-region 70% and 1.13 factors. The usual work-from-home share (35.4%) cannot establish day-specific attendance for all regional jobs. [ACS mode table definitions](https://api.census.gov/data/2024/acs/acs5/groups/B08301.html).

The high sensitivity shifts a 15% chance of switching away from a car only for selected shorter commutes up to 3 km. It removes those represented car trips only. Alternative transport is an assumed substitution and is not simulated. Vehicle IDs may be renumbered after removal. The paired SUMO configuration and seed are retained and this alternative differs jointly in access strength and mode. Population growth is outside the fixed-population traffic simulation. As a separate scale check, if 20% of the represented households were new to the region, the retained participation fraction implies roughly 70 newly scheduled work vehicles. Applying the ACS departure-share benchmark would imply about 118. Both checks omit changes in non-work travel, employment and mode that might accompany population growth. This arithmetic is not a simulated result.

## Network, signal and traffic evidence

The central and sensitivity cases reuse the existing expanded network, route-cache fingerprint, 177,811-row morning demand, frozen gateway mapping, 6:30–8:30 AM measurement window, seed 367, and SUMO 1.29.0 settings. The simulator retains limited mesoscopic junction behavior, with the optional green-split traffic-light penalty set to zero. The previously paired signal diagnostic changed only that penalty. Unfinished trips fell from 83,885 at 1 to 32,557 at 0, never-inserted demand from 8,000 to 3,633, and teleports from 1,379 to 464. SUMO reported 15,644 warnings about potential incorrect short-edge flow reductions with the nonzero setting. This justifies rejecting that particular artifact for the released configuration. It does not establish defensible signal timing, capacity or queue spillback throughout the region.

The new [Caltrans screenline audit](diagnostics/reconciled-caltrans-audit.json) uses official postmile geometry and the actual recorded observation hour, plus location, route and direction. At northbound US 101 Santa Clara County PM 48.103, the October 2022 Wednesday 7:00 AM observation recorded 6,230 crossings. The corresponding modeled hour on a nearby directional mainline edge has 6,157 entries, 1.2% fewer. The sensor’s relation to any separately mapped lanes and ramps remains uncertain. At westbound SR 237 PM 9.335 in Milpitas, the April 2022 Monday 7:00 AM count was 4,602; the nearby model link records 802 entries (−82.6%). Here the converted mainline is classified as trunk, and the revised crosswalk admits trunk links on SR 237. The observed SR 84 hour at PM 21.537 extends beyond the model window. The two usable checks reveal uneven baseline agreement, including a large local undercount. The SR 237 matched link has four modeled lanes and a 45 mph limit. The model averages about 44 mph there over the two-hour measurement period. The high modeled speed alongside low entries does not establish whether the low count stems from gateway allocation, upstream turn assignments, an incomplete station match or missing demand. In particular, the LODES preparation deliberately drops trips whose endpoints are both outside the modeled bounds, and that omits through travel that may use regional corridors. Nearby detector, ramp and lane assignments and weekday differences still matter. These comparisons do not validate representative weekday speeds, interchange performance, or regional capacities. SUMO reports three capacity warnings on internal links where the traffic classes cannot use all lanes. A regionwide lane-queue change would need testing against observations before using it to estimate housing effects. VTA monitoring provides qualitative evidence of congested sections of US 101 and SR 237 but uses different sites and a different time/aggregation metric. The frozen baseline leaves 3,633 vehicles outside the network. Four directional starting links on Woodside Road (CA 84) account for 3,616 of them (99.5%). The SUMO network models two 35 mph lanes on each of these links. This is a localized gateway/queue vulnerability. The data do not identify whether gateway assignment, downstream capacity, signals or demand timing explains the observed-model gap. No capacity was changed and no detector-based fit was performed. See [earlier signal diagnostics](methodology.md) for the locations and comparison. Do not infer a causal effect from single-seed differences.

## Reproduce

~~~sh
source .venv/bin/activate
python tools/prepare_relocation_evidence.py
python tests/test_reconciled_demand.py
python tools/audit_caltrans_postmiles.py
python tools/audit_acs_relocation.py
python tools/run_reconciled.py central low high observed-window
python tools/summarize_reconciled_pairs.py
python tools/package_relocation_sensitivity.py
python tools/prepare_resident_insights.py
python tools/build_standalone.py
python tools/build_hosted.py
~~~

The expanded archive restores exact network, demand and route pairs. The compressed reconciled trip records, route-origin list, paired-route audit and warnings in data/processed/diagnostics/reconciled-am-100 recompute the paired work-trip and insertion statistics without a new simulation. The archive includes SHA-256 hashes. The main and auxiliary LODES files and ACS and Caltrans sources are in the dataset manifest. The correction runner writes a new playback case and leaves prior playback files untouched. The lower and higher sensitivity runs require no FCD recording. Use identical build inputs to compare results.

## Reconciled morning results

| Measurement | Existing housing | Earlier 2,368 homes | Reconciled 3,725 homes |
| --- | ---: | ---: | ---: |
| Scheduled and routed | 177,811 | 177,811 | 177,811 |
| Entered | 174,178 | 173,664 | 174,208 |
| Never entered | 3,633 | 4,147 | 3,603 |
| Arrived | 141,621 | 141,171 | 141,779 |
| Unfinished after entry | 32,557 | 32,493 | 32,429 |
| Logged teleports | 464 | 508 | 426 |
| Miles traveled in the measured period | 1,959,768.5 | 1,955,141.0 | 1,954,919.9 |
| Vehicle hours on measured links | 76,670.5 | 77,212.0 | 76,738.9 |

The reconciled case's baseline comparison is −4,848.6 vehicle miles (−0.25%) and +68.4 vehicle hours (+0.09%). Both housing capacity and the assignment rule change between the earlier and reconciled cases. Across the 306 redirected work trips scheduled in the reporting period, 214 arrived in the baseline and 257 in the new case. The 200 usable pairs averaged 13.32 minutes less, with a 13.92-minute reduction at the median. Of the 60 represented inbound Palo Alto work trips, 46 had valid pairs and averaged 22.02 minutes less. The travel-time comparison includes entry delay and removes trips missing either arrival and trips with logged teleports. This analysis describes a selected synthetic relocating cohort that was already sampled toward shorter work trips. It is not a regionwide commute saving. The four Woodside Road starting links still account for 3,590 of the 3,603 never-entered vehicles. The housing relocation correction does not repair that background gateway bottleneck. See [paired trip diagnostics](diagnostics/reconciled-paired-trips.json).

## Completed sensitivity runs

Every row compares the same synthetic morning baseline (177,811 scheduled cars, 1,959,768.5 vehicle miles and 76,670.5 vehicle hours). The cases share the route network, signal settings, measurement window and seed.

| Same 3,725-home inventory | Work trips selected | Palo Alto workplaces | Scheduled vehicles | Never entered | Completed | Peak vehicle miles vs. baseline | Peak vehicle hours vs. baseline |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lower access influence | 350 | 46 | 177,811 | 4,149 | 140,794 | −0.453% | +0.774% |
| Central | 350 | 72 | 177,811 | 3,603 | 141,779 | −0.247% | +0.089% |
| Higher access influence and mode shift | 350 | 98 | 177,793 | 3,680 | 141,404 | −0.571% | +0.451% |
| ACS departure-share comparison | 588 | 122 | 177,811 | 3,637 | 143,071 | +0.543% | −1.160% |

All scheduled trips routed. The higher-access case substitutes other modes for 18 scheduled car commutes based on the documented short-trip assumption. It changes both job-access weighting and mode. The ACS case changes only the share of the relocating cohort represented in the modeled commute period, while holding each selected trip’s original scheduled time. Vehicle miles and hours reverse direction in that case, so neither regional effect is directionally robust across these assumptions. The diagnostics display queue and completion differences because those also affect the amount of travel measured. These cases use one seed. The alternative diagnostics have road and trip statistics with no recorded playback. See [comparison outputs](../data/processed/relocation-sensitivity.json).
