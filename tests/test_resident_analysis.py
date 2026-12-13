"""Verify resident metrics directly against the eight published speed and exposure records."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from prepare_resident_insights import decode, peak_record  # noqa: E402

PROCESSED = ROOT / 'data/processed'


def read(path):
    return json.loads(path.read_text())


class ResidentAnalysis(unittest.TestCase):
    def test_exposure_and_coverage(self):
        self.assertIsNone(peak_record([{0:(10,27,5,0)}], 0))
        self.assertIsNone(peak_record([{0:(20,27,4,0)}], 0))
        self.assertEqual(peak_record([{0:(20,20,2,3)}, {0:(60,10,5,0)}],0),12.5)

    def test_directional_and_route_metrics_match_published_bins(self):
        data = read(PROCESSED / 'resident-insights.json')
        network = read(PROCESSED / "expanded-network.json")
        for case in data['runs']:
            scenario = read(PROCESSED / 'expanded-playback' / (case['id']+'.json'))
            self.assertEqual(case['metrics'],scenario['metrics'])
            bins = decode(scenario)
            for probe in data['screenlines']:
                edge = probe['edge']
                records = [block.get(edge, (0,0,0,0)) for block in bins]
                used = probe['values'][case['id']]
                seconds = sum(r[0] for r in records)
                self.assertEqual(used['counts'],[r[2] for r in records])
                self.assertEqual(used['count'],sum(r[2] for r in records))
                if used['mph'] is not None:
                    speed = sum(r[0]*r[1] for r in records)/seconds
                    self.assertAlmostEqual(used['mph'],speed*(3600/1609.344),places=2)
            for route in data['routes']:
                seconds = 0
                for edge in route['edges']:
                    speed = peak_record(bins,edge)
                    if not speed:
                        seconds = None
                        break
                    seconds += network['edges'][edge][3]/speed
                actual = route['scenarios'][case['id']]['minutes']
                self.assertEqual(actual,round(seconds/60,2) if seconds is not None else None)

    def test_trip_cohorts_have_explicit_denominators(self):
        cohorts = read(PROCESSED / 'resident-cohorts.json')['groups']
        region = cohorts[0]
        self.assertEqual((region['scheduled'],region['matched']),(138500,105384))
        for group in cohorts:
            self.assertLessEqual(group['matched'],group['scheduled'])
            self.assertEqual(group['matched']+group['teleportExcluded']+group['beforeOnly'],group['baselineCompleted'])
            self.assertEqual(group['matched']+group['teleportExcluded']+group['afterOnly'],group['futureCompleted'])
            for field in ('faster','slower'):
                counts = [group['thresholds'][str(n)][field] for n in (1,3,5)]
                self.assertTrue(group['matched']>=counts[0]>=counts[1]>=counts[2]>=0)


if __name__ == '__main__':
    unittest.main()
