"""Exercise site matching, stable pairing and optional mode shifts with known toy demand."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from reconciled_demand import allocate


class ReconciledDemand(unittest.TestCase):
    def setUp(self):
        self.config={'seed':20,'homeOccupancy':1,'workersPerHome':1,'weekdayAttendance':1,
                     'autoPersonShare':1,'autoOccupancy':1,'peakWindowShare':1,'personsPerHome':2}
        self.base=[
            [1900,'old-n','near','long','jobP','work',0],
            [2000,'old-s','south','short','south','work',1],
            [900,'bg-orig','bg-dest','long','jobP','background',0],
            [1500,'external','north','NW','jobP','work',2],
        ]
        self.site=[{'id':'test','units':1,'restricted':1,'coordinates':[0,0],'access':['new']}]
        self.zones={'long':[-.2,0],'short':[.25,0],'jobP':[.005,0],'south':[.25,0]}
        self.earnings={'jobP':[10,10,0],'south':[0,0,1]}

    def test_fixed_population(self):
        out,a=allocate(self.base,self.site,self.zones,self.earnings,self.config,1.4)
        self.assertEqual(len(out),len(self.base))
        self.assertEqual([r[1] for r in out],['new','old-s','new','external'])
        self.assertEqual([r[2:] for r in out],[r[2:] for r in self.base])
        self.assertEqual([r[0] for r in out],[r[0] for r in self.base])
        self.assertEqual(a['changes']['withinMeasurementWindow'],1)
        self.assertEqual(a['changes']['existingNonworkTripsRelocated'],1)
        self.assertEqual(a['changes']['existingPaloAltoInboundWorkersRelocated'],1)
        self.assertEqual(allocate(self.base,self.site,self.zones,self.earnings,self.config,1.4),(out,a))
        self.assertEqual(self.base[0][1],'old-n')

    def test_mode_shift_removes_only_matching_shorter_work_car(self):
        out,a=allocate(self.base,self.site,self.zones,self.earnings,self.config,1.4,mode_switch=1)
        self.assertEqual(a['changes']['workCarTripsModeShifted'],1)
        self.assertEqual(len(out),len(self.base)-1)
        self.assertIn('bg-dest',[row[2] for row in out])


if __name__=='__main__':
    unittest.main()
