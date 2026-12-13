"""Generate paired fixed-population relocation scenarios without changing the released base."""
from collections import Counter
from math import exp, hypot, log1p
from random import Random


def distance(a, b):
    return 111.2*hypot(.794*(a[0]-b[0]),a[1]-b[1])


def allocate(base, sites, zones, earnings, cfg, strength, mode_switch=0):
    """Select distinct baseline vehicle cohorts using access and earnings proxies."""
    rng = Random(cfg['seed']+1910)
    work = [(i,row[3],row[4]) for i,row in enumerate(base) if row[5]=='work'
            and row[3] in zones and row[4] in zones and not row[3].endswith('P')]
    # Reuse independent selection uniforms across sensitivity runs.
    candidates = [(i,home,job,-log1p(-rng.random()),
                   distance(zones[home],zones[job])) for i,home,job in work]
    factor = (cfg['homeOccupancy']*cfg['workersPerHome']*cfg['weekdayAttendance']*
              cfg['autoPersonShare']/cfg['autoOccupancy']*cfg['peakWindowShare'])
    # Cumulative quota preserves the rounded total and distributes restricted slots
    # over projects without rounding every small project to zero.
    moved, removed, changes = {}, set(), Counter()
    out = [row.copy() for row in base]
    homes = restricted = allocated = affordable = 0
    distance_delta = 0
    for site in sites:
        homes += site['units']
        restricted += site['restricted']
        slots = round(homes*factor)-allocated
        qualified = min(slots,round(restricted*factor)-affordable)
        allocated += slots
        affordable += qualified
        if not slots:
            continue
        coords = site['coordinates']
        by_job = {}
        for _,_,j,_,_ in candidates:
            if j in by_job:
                continue
            low,mid,high = earnings.get(j,(1,1,1))
            total = max(1,low+mid+high)
            by_job[j] = (distance(coords,zones[j]), (low+mid)/total,high/total)
        # Exponential race implements weighted sampling without replacement.
        for is_restricted,count in [(True,qualified),(False,slots-qualified)]:
            if not count:
                continue
            scored = []
            for idx,home,job,key,old in candidates:
                if idx in moved:
                    continue
                new, lower, upper = by_job[job]
                # A soft proxy, since LODES reports job earnings, not household income.
                earn_weight = .15 + (.85*lower if is_restricted else .85*upper)
                access_weight = exp(strength*max(-3,min(3,(old-new)/10)))
                # Keep some workers whose commutes get longer. Other household
                # members and preferences can lead to outward commuting.
                scored.append((key/(earn_weight*access_weight),idx,old,new))
            for _,idx,old,new in sorted(scored)[:count]:
                row = out[idx]
                access = [edge for edge in site['access'] if edge != row[2]]
                if not access:
                    raise ValueError('No non-degenerate road access at '+site['id'])
                edge = access[idx % len(access)]
                row[1] = edge
                moved[idx] = edge
                if new <= 3 and new < old and rng.random()<mode_switch:
                    removed.add(idx)
                changes['existingWorkersRelocated'] += 1
                changes['existingPaloAltoInboundWorkersRelocated'] += row[4].endswith('P')
                changes['shorterWorkTrips'] += new < old
                changes['longerWorkTrips'] += new > old
                changes['withinMeasurementWindow'] += 1800<=row[0]<9000
                changes['incomeRestrictedSlots'] += is_restricted
                distance_delta += new-old
    by_cohort = {base[i][6]:edge for i,edge in moved.items()}
    for idx,row in enumerate(out):
        if row[5]=='background' and row[6] in by_cohort and by_cohort[row[6]]!=row[2]:
            row[1] = by_cohort[row[6]]
            changes['existingNonworkTripsRelocated'] += 1
    changes['workCarTripsModeShifted'] = len(removed)
    assert len(moved)==allocated and all(a[0]==b[0] and a[2:]==b[2:] for a,b in zip(base,out,strict=True))
    allocation = {'units':homes,'occupied':round(homes*cfg['homeOccupancy']),
                  'residents':round(homes*cfg['homeOccupancy']*cfg['personsPerHome']),
                  'estimatedWorkers':round(homes*cfg['homeOccupancy']*cfg['workersPerHome']),
                  'projects':[[s['id'],s['units']] for s in sites], 'changes':dict(changes),
                  'workVehicleRatePerHome':factor,'estimatedStraightLineChangeKm':round(distance_delta,1),
                  'scheduledTripsBefore':len(base),'scheduledTripsAfter':len(base)-len(removed),
                  'accessStrength':strength,'modeSwitchProbability':mode_switch,
                  'populationAssumption':'Fixed regional population; selected existing work and proxy non-work trips change home-side origin only.',
                  'relocationModel':'Access and earnings weighted'}
    return [row for i,row in enumerate(out) if i not in removed], allocation
