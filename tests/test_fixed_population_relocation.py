"""Regression checks for fixed-population, origin-only housing relocation."""
import json
import tempfile
import unittest
from pathlib import Path

import run_simulations as model


class Net:
    pass


class FixedPopulationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.processed=Path(self.temp.name)
        self.old_processed=model.PROCESSED
        self.old_nearby=model.nearby
        model.PROCESSED=self.processed
        model.nearby=lambda *args,**kwargs:['site-in','site-out']
        (self.processed/'housing.json').write_text(json.dumps({'projects':[{
            'id':'site-1','name':'Example site','address':'1 Main St','coordinates':[-122.1,37.4],
            'scenarioUnits':100,'scenarioGroup':'verified-active'}]}))
        self.census_path=self.processed/'commutes.json'
        self.census_path.write_text(json.dumps({'flows':[
            ['home-a','P',100],['home-a','OUTWORK',100],['P','P',20],['outside','P',50]]}))
        self.baseline=[]
        cohort=0
        for job in ('P','OUTWORK'):
            for n in range(20):
                self.baseline.append([100+n,'origin-'+str(n),'work-'+job,'home-a',job,'work',cohort])
                cohort+=1
        for n in range(12):
            source=self.baseline[n]
            self.baseline.append([200+n,source[1],source[2],source[3],source[4],'background',source[6]])

    def tearDown(self):
        model.PROCESSED=self.old_processed
        model.nearby=self.old_nearby
        self.temp.cleanup()

    def test_workplace_and_departure_are_preserved_without_trip_growth(self):
        result,allocation=model.housing_changes(self.baseline,{},Net(),set(),1.0,False,False,self.census_path)
        self.assertEqual(len(result),len(self.baseline))
        self.assertEqual(sum(row[5]=='work' for row in result),40)
        self.assertEqual(sum(row[5]=='background' for row in result),12)
        self.assertEqual(allocation['units'],100)
        self.assertEqual(allocation['scheduledTripsBefore'],allocation['scheduledTripsAfter'])
        self.assertEqual(allocation['changes']['existingWorkersRelocated'],9)
        original={row[6]:row for row in self.baseline if row[5]=='work'}
        moved=[row for row in result if row[5]=='work' and row[1]=='site-in']
        self.assertEqual(len(moved),9)
        self.assertTrue(all(row[2]==original[row[6]][2] for row in moved))
        self.assertTrue(all(row[0]==original[row[6]][0] for row in moved))
        self.assertEqual(allocation['changes']['existingPaloAltoInboundWorkersRelocated'],5)

    def test_zero_housing_leaves_all_demand_rows_unchanged(self):
        result,allocation=model.housing_changes(self.baseline,{},Net(),set(),0.0,False,False,self.census_path)
        self.assertEqual(result,self.baseline)
        self.assertEqual(allocation['units'],0)
        self.assertEqual(allocation['scheduledTripsBefore'],allocation['scheduledTripsAfter'])


if __name__=='__main__':
    unittest.main()
