"""Capture an auditable subset of ACS rent and commute departure timing tables."""
import csv
import json

import requests
from acquire_data import CACHE, ROOT

GEOGRAPHIES = {
    '0500000US06001':'Alameda County','0500000US06081':'San Mateo County',
    '0500000US06085':'Santa Clara County','1600000US0620956':'East Palo Alto',
    '1600000US0626000':'Fremont','1600000US0655282':'Palo Alto',
    '1600000US0660102':'Redwood City','1600000US0668000':'San Jose',
}
SOURCE='https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/'


def main():
    folder=CACHE/'correction'
    rent={}; timing={}
    for table in ('b25064','b08302'):
        file=folder/f'{table}.psv'
        if not file.is_file():
            folder.mkdir(exist_ok=True)
            with requests.get(SOURCE+f'acsdt5y2024-{table}.dat',stream=True,timeout=60) as response:
                response.raise_for_status()
                with file.open('wb') as handle:
                    for line in response.iter_lines():
                        geo=line.split(b'|',1)[0].decode()
                        if geo=='GEO_ID' or geo in GEOGRAPHIES:
                            handle.write(line+b'\n')
        with file.open() as stream:
            for row in csv.DictReader(stream,delimiter='|'):
                city=GEOGRAPHIES.get(row['GEO_ID'])
                if not city:
                    continue
                if table=='b25064':
                    rent[city]={'medianGrossRent':int(row['B25064_E001']),'marginOfError':int(row['B25064_M001'])}
                else:
                    counts=[int(row[f'B08302_E{i:03}']) for i in range(1,16)]
                    timing[city]={'nonHomeWorkers':counts[0],
                        'reportWindowShare':round(sum(counts[5:9])/counts[0],4),
                        'generatedWindowShare':round((sum(counts[4:8])+counts[8]/3)/counts[0],4),
                        'binCounts':counts[1:]}
    output={'period':'2020–2024 ACS five-year', 'rent':rent,'departures':timing,
            'scope':'Resident workers who worked outside the home; published half-hour bins sum exactly for 6:30–8:29. The 6:00–8:09 approximation assigns one third of the 8:00–8:29 bin. These are all modes and work locations.',
            'sources':[SOURCE+'acsdt5y2024-b25064.dat',SOURCE+'acsdt5y2024-b08302.dat',
                       'https://api.census.gov/data/2024/acs/acs5/groups/B08302.html']}
    (ROOT/'research/diagnostics/reconciled-acs-benchmarks.json').write_text(json.dumps(output,indent=2)+'\n')
    print({city:point['generatedWindowShare'] for city,point in timing.items()})


if __name__=='__main__':
    main()
