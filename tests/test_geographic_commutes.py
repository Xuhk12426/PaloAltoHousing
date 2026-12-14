import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/processed/resident-geographic-routes.json'

class GeographicCommuteRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(DATA.read_text())
        cls.locations={item['id']:item for item in cls.data['locations']}
        cls.routes={item['id']:item for item in cls.data['routes']}

    def test_shared_directory_has_nearby_modeled_road_access(self):
        self.assertEqual(self.data['version'],3)
        self.assertEqual(len(self.locations),32)
        for place in self.locations.values():
            self.assertTrue(place['accessOptions'])
            self.assertLessEqual(place['accessOptions'][0]['offsetM'],2000)
            self.assertTrue(place['accessOptions'][0]['road'])

    def test_resident_journeys_are_connected_in_both_directions(self):
        pairs=[('san-jose-north','paloalto-downtown'),('san-jose-downtown','mountainview-downtown'),
               ('san-jose-south','sunnyvale-north'),('cupertino-west','stanford'),
               ('sunnyvale-downtown','redwood-downtown'),('fremont-north','san-jose-north'),
               ('paloalto-downtown','menlopark-downtown')]
        for a,b in pairs:
            for origin,destination in ((a,b),(b,a)):
                route=self.routes[f'{origin}|{destination}|any']
                self.assertGreater(len(route['edges']),1)
                self.assertEqual(route['fromAccess']['edge'],route['edges'][0])
                self.assertEqual(route['toAccess']['edge'],route['edges'][-1])
                self.assertGreater(route['miles'],0)
                self.assertGreaterEqual(len(route['points']),2)
                self.assertIn('passenger-legal SUMO edge connections',route['routingNote'])

    def test_preferred_corridors_are_real_network_paths(self):
        self.assertEqual(len(self.data['preferredRoads']),13)
        for route in self.data['routes']:
            self.assertIn(route['preference'],['any',*[x['id'] for x in self.data['preferredRoads']]])
            self.assertEqual(len(route['edges']),len(set(route['edges'])),'shortest route must not cycle')

    def test_statistics_do_not_fill_unmeasured_route_sections(self):
        for route in self.data['routes']:
            for case in route['scenarios'].values():
                peak=case['peak']
                self.assertLessEqual(peak['coverage'],peak['segments'])
                self.assertLessEqual(peak['distanceCoverage'],1)
                self.assertGreaterEqual(peak['coveredMeters'],0)
                self.assertEqual(peak['minutes'] is not None,peak['coverage']==peak['segments'])
                self.assertEqual(len(case['bins']),8)
                self.assertEqual(len(case['binCoverage']),8)
                self.assertTrue(all(0<=n<=peak['segments'] for n in case['binCoverage']))
                self.assertTrue(all(0<=n<=1 for n in case['binDistanceCoverage']))

    def test_common_measured_stretches_are_supported_and_explicitly_partial(self):
        expected={'am-25','am-50','am-75','am-100','am-expanded-100','am-reconciled-100','pm-100'}
        self.assertTrue(self.routes['san-jose-north|paloalto-downtown|any']['comparisons']['am-reconciled-100'])
        for route in self.routes.values():
            self.assertTrue(expected.issubset(route['comparisons']))
            for comparison in route['comparisons'].values():
                if comparison is None:
                    continue
                self.assertGreaterEqual(comparison['meters'],402.336)
                self.assertGreaterEqual(comparison['segments'],3)
                self.assertGreater(comparison['beforeMinutes'],0)
                self.assertGreater(comparison['afterMinutes'],0)
                self.assertGreaterEqual(comparison['minExposureS'],20)
                self.assertGreaterEqual(comparison['minEntries'],5)
                self.assertGreater(comparison['routeShare'],0)
                self.assertLessEqual(comparison['routeShare'],1)

if __name__=='__main__':
    unittest.main()
