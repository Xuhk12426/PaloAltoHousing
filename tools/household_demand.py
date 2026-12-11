"""Analytical household sensitivities. Outputs are demand estimates, not SUMO runs."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Scenario choices, not empirical estimates of future occupants.
CASES = {
    "Lower relocation": dict(occupancy=.92, workers=1.05, attendance=.60, local=.15,
                             relocation=.35, nonwork_scale=.8, pm_share=.50, am_scale=.9),
    "Central": dict(occupancy=.95, workers=1.20, attendance=.70, local=.25,
                    relocation=.60, nonwork_scale=1, pm_share=.62, am_scale=1),
    "Higher relocation": dict(occupancy=.98, workers=1.35, attendance=.80, local=.35,
                              relocation=.80, nonwork_scale=1.2, pm_share=.74, am_scale=1.1),
}
# Daily person-trip legs per occupied household by purpose, with exploratory
# AM/PM shares and persons per vehicle. Rates are sensitivity inputs.
PURPOSES = {
    "School and childcare": (1.0, .28, .20, 1.65),
    "Shopping and errands": (1.6, .08, .23, 1.28),
    "Medical and personal": (1.3, .13, .20, 1.25),
    "Social and other": (1.5, .08, .18, 1.60),
}


def profile(tables):
    work = tables["B08301"]["estimate"]
    departures = tables["B08302"]["estimate"]
    cars = tables["B08201"]["estimate"]
    onsite = work["B08301001"] - work["B08301021"]
    carpool_vehicles = sum(work[f"B08301{index:03}"] / occupants
                           for index, occupants in enumerate((2, 3, 4, 5.5, 7), 5))
    # Generation 6:00–8:10. Assume departures uniform within the 8:00 bin.
    am_departures = sum(departures[f"B08302{k:03}"] for k in range(5, 9))
    am_departures += departures["B08302009"] / 3
    return {
        "peoplePerHome": tables["B25010"]["estimate"]["B25010001"],
        "amDepartureShare": am_departures / departures["B08302001"],
        "onsiteAutoPersonShare": work["B08301002"] / onsite,
        "vehiclesPerOnsiteWorker": (work["B08301003"] + carpool_vehicles) / onsite,
        "workFromHomeShare": work["B08301021"] / work["B08301001"],
        "noVehicleShare": cars["B08201002"] / cars["B08201001"],
        "vehiclesPerHomeLowerBound": sum(k * cars[f"B08201{k+2:03}"] for k in range(1,5)) / cars["B08201001"],
    }


def estimate(homes, case, local, county, inbound_pool=None):
    occupied = homes * case["occupancy"]
    workers = occupied * case["workers"]
    onsite = workers * case["attendance"]
    vehicle_availability = local if case["nonwork_scale"] <= 1 else county
    local_worker_legs = onsite * case["local"]
    relocated = local_worker_legs * case["relocation"]
    inbound_conversion = county["vehiclesPerOnsiteWorker"]
    local_conversion = local["vehiclesPerOnsiteWorker"]
    other_person = other_vehicle = other_am = other_pm = 0
    for person_rate, am, pm, occupancy in PURPOSES.values():
        legs = occupied * person_rate * case["nonwork_scale"]
        vehicles = legs * (1 - vehicle_availability["noVehicleShare"]) * .66 / occupancy
        other_person += legs
        other_vehicle += vehicles
        other_am += vehicles * am
        other_pm += vehicles * pm

    def peak(share, other):
        local_trips = local_worker_legs * share * local_conversion
        outbound = (onsite - local_worker_legs) * share * inbound_conversion
        inbound_replaced = relocated * share * inbound_conversion
        if inbound_pool is not None:
            inbound_replaced = min(inbound_replaced, inbound_pool)
        total = local_trips + outbound + other
        return dict(vehicleTrips=total, localWork=local_trips, outbound=outbound,
                    other=other, inboundReplaced=inbound_replaced, netVehicleTrips=total-inbound_replaced)

    am = peak(min(1, county["amDepartureShare"] * case["am_scale"]), other_am)
    pm = peak(case["pm_share"], other_pm)
    daily = peak(1, other_vehicle)
    return dict(homes=homes, occupiedHomes=occupied, residents=occupied*local["peoplePerHome"],
                employedResidents=workers, onsiteWorkers=onsite, vehicleAvailability=1-vehicle_availability["noVehicleShare"],
                householdVehicles=occupied*vehicle_availability["vehiclesPerHomeLowerBound"],
                dailyPersonTrips=2*onsite+other_person, dailyVehicleTrips=2*(daily["vehicleTrips"]-other_vehicle)+other_vehicle,
                am=am, pm=pm, relocatingWorkers=workers*case["local"]*case["relocation"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acs", type=Path, default=ROOT/"research/household-acs.json")
    args = parser.parse_args()
    raw = json.loads(args.acs.read_text())["data"]
    local, county = map(profile, (raw["16000US0655282"], raw["05000US06085"]))
    housing = json.loads((ROOT/"data/processed/housing.json").read_text())["projects"]
    verified = sum(p["scenarioUnits"] for p in housing if p.get("scenarioGroup")=="verified-active")
    estimated = sum(p["scenarioUnits"] for p in housing if p.get("scenarioGroup")=="expanded-gross-as-net-estimate")
    capacities = [0, verified, verified+estimated, 4000]
    output = dict(local=local, county=county, cases=CASES, purposes=PURPOSES,
                  casesByHomes={n:{label:estimate(n,case,local,county) for label,case in CASES.items()} for n in capacities})
    (ROOT/"research/household-demand.json").write_text(json.dumps(output,indent=2)+"\n")


if __name__=="__main__":
    main()
