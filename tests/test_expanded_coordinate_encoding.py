import unittest

from export_traffic import coordinate_system, point


class ExpandedCoordinateTests(unittest.TestCase):
    def test_expanded_network_bounds_fit_unsigned_coordinate_encoding(self):
        bounds = (-122.4264, 37.1571, -121.6695, 37.6532)
        encoded = [point(bounds[x], bounds[y], 'expanded')
                   for x, y in ((0, 1), (0, 3), (2, 1), (2, 3))]
        self.assertTrue(all(0 <= v <= 65535 for pair in encoded for v in pair))

    def test_stable_network_coordinate_system_is_unchanged(self):
        self.assertEqual(coordinate_system('region'), ((-122.40, 37.15), 85000))


if __name__ == '__main__':
    unittest.main()
