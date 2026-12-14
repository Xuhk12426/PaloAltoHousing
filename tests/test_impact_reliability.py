"""Regression checks for evidence-based default map emphasis."""
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from build_hosted import impact_reliability


class ImpactReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload=impact_reliability(167669)
        cls.edges=cls.payload['edges']

    def edge_named(self,name,length=None):
        matches=[v for v in self.edges.values() if v['road']==name and (length is None or v['lengthM']==length)]
        self.assertTrue(matches,(name,length))
        return matches[0]

    def test_seed_paired_and_focused_links_are_classified(self):
        self.assertEqual(len(self.edges),23)
        self.assertIn('22 specifically audited links',self.payload['method'])
        edge=self.edges['135571']
        self.assertEqual(edge['edgeId'],'860806079')
        self.assertEqual(edge['lengthM'],234)
        self.assertAlmostEqual(edge['seed367Mph'],-43.30,places=2)
        self.assertAlmostEqual(edge['seed368Mph'],9.30,places=2)
        self.assertTrue(edge['defaultMuted'])
        self.assertTrue(edge['diagnosticOnly'])

    def test_unstable_changes_of_either_sign_are_muted(self):
        for edge in self.edges.values():
            if edge['seedSensitive']:
                self.assertTrue(edge['defaultMuted'])
                self.assertTrue(edge['defaultReason'])
        self.assertTrue(self.edge_named('Donohoe Street',32)['defaultMuted'])
        self.assertTrue(self.edge_named('Lean Avenue',48)['defaultMuted'])
        self.assertTrue(self.edge_named('Lakeshore Drive',83)['defaultMuted'])

    def test_short_low_exposure_spike_is_muted_but_retained(self):
        edge=self.edge_named('East Trimble Road',6)
        self.assertTrue(edge['defaultMuted'])
        self.assertFalse(edge['seedSensitive'])
        self.assertLess(edge['baselineExposure367'],500)
        self.assertLess(edge['baselineExposure368'],500)
        self.assertAlmostEqual(edge['seed367Mph'],-57.84,places=2)
        self.assertAlmostEqual(edge['seed368Mph'],-56.24,places=2)
        bridge=self.edge_named('SR‑84',7)
        self.assertTrue(bridge['seedSensitive'])
        self.assertFalse(bridge['shortLowExposure'])

    def test_reproducible_approach_queue_is_not_muted(self):
        edge=self.edge_named('East Trimble Road',188)
        self.assertFalse(edge['defaultMuted'])
        self.assertLess(edge['seed367Mph'],-30)
        self.assertLess(edge['seed368Mph'],-30)

    def test_positive_and_negative_seed_reversals_receive_same_rule(self):
        reversals=[v for v in self.edges.values() if v['seed367Mph']*v['seed368Mph']<0
                   and max(abs(v['seed367Mph']),abs(v['seed368Mph']))>=1]
        self.assertGreater(len(reversals),0)
        self.assertTrue(all(v['defaultMuted'] for v in reversals))
        self.assertTrue(any(v['seed367Mph']<0<v['seed368Mph'] for v in reversals))
        # Ranking and suppression use absolute speed deltas, not whether the
        # diagnostic happens to show an improvement or deterioration.
        self.assertTrue(all(abs(v['seed367Mph']-v['seed368Mph'])>
                            (abs(v['seed367Mph'])+abs(v['seed368Mph']))/2 for v in reversals))


if __name__=='__main__':
    unittest.main()
