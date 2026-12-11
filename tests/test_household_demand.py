import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from household_demand import CASES, ROOT, estimate, profile


class HouseholdDemandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((ROOT/"research/household-acs.json").read_text())["data"]
        cls.city = profile(data["16000US0655282"])
        cls.county = profile(data["05000US06085"])

    def test_baseline_and_capacity(self):
        published = json.loads((ROOT/"research/household-demand.json").read_text())
        self.assertEqual(set(published["casesByHomes"]), {"0", "2368", "2831", "4000"})
        result = estimate(0, CASES["Central"], self.city, self.county)
        self.assertEqual(result["dailyVehicleTrips"], 0)
        self.assertEqual(result["am"]["inboundReplaced"], 0)

    def test_census_mode_and_time_denominators(self):
        self.assertAlmostEqual(self.county["amDepartureShare"], .37707181448)
        self.assertAlmostEqual(self.city["vehiclesPerOnsiteWorker"], .71535946167)
        self.assertLess(self.city["vehiclesPerOnsiteWorker"], self.city["onsiteAutoPersonShare"])

    def test_accounting(self):
        case = dict(CASES["Central"], nonwork_scale=0, occupancy=1, workers=1,
                    attendance=.5, local=1, relocation=1, pm_share=.5)
        observed = dict(self.city, vehiclesPerOnsiteWorker=.5, amDepartureShare=.5)
        previous = dict(observed, vehiclesPerOnsiteWorker=1)
        result = estimate(100, case, observed, previous)
        self.assertEqual(result["dailyPersonTrips"], 100)
        self.assertEqual(result["dailyVehicleTrips"], 50)
        self.assertEqual(result["am"]["vehicleTrips"], 12.5)
        self.assertEqual(result["am"]["inboundReplaced"], 25)
        self.assertEqual(result["am"]["netVehicleTrips"], -12.5)
        capped = estimate(100, case, observed, previous, inbound_pool=10)
        self.assertEqual(capped["am"]["netVehicleTrips"], 2.5)
        self.assertEqual(result, estimate(100, case, observed, previous))


if __name__ == "__main__":
    unittest.main()
