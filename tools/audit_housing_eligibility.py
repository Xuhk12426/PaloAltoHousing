"""Create a reproducible, project-by-project housing scenario eligibility audit."""
import csv, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
h=json.loads((ROOT/'data/processed/housing.json').read_text())
review={r['key']:r for r in csv.DictReader((ROOT/'research/project_review.tsv').open(),delimiter='\t')}
rows=[]
for p in h['projects']:
    group=p.get('scenarioGroup','excluded-pending-review')
    if group=='verified-active':
        decision='Verified active scenario';reason='Human-reviewed net additions and active formal pipeline stage are documented.';lo=hi=p['scenarioUnits'];confidence='high'
    elif group=='expanded-gross-as-net-estimate':
        decision='Expanded high-case estimate';reason='Official dashboard provides active proposed gross units and a verified site coordinate; previous residential units are unavailable, so net additions are bounded from zero to gross. Expanded case assumes zero replacements.';lo=0;hi=p['gross'];confidence='low'
    elif p['status']=='completed':
        decision='Excluded';reason='Completed homes are part of the baseline and must not be added again.';lo=hi=0;confidence='high'
    elif p['status']=='preliminary':
        decision='Excluded';reason='Prescreening or preliminary concept without a sufficiently established active development application.';lo=hi=0;confidence='medium'
    else:
        decision='Excluded pending evidence';reason='Active stage or net additional housing could not be established from the retained record; unknown is not treated as zero capacity.';lo=0;hi=p['gross'];confidence='low'
    if p['id'] in ('75bde313','4805f7e9') and group=='excluded-pending-review':
        reason='Current City case description confirms demolition of existing residential buildings. Replacement dwelling count could not be confirmed in the reviewed linked plans.'
        hi=p['gross']-1
    source='; '.join(a['url'] for a in p.get('links',[])) or 'Unavailable in retained project record'
    rows.append({'id':p['id'],'name':p['name'],'address':p['address'],'status':p['status'],'gross':p['gross'],'existingResidentialReplaced':None if p.get('net') is None else p['gross']-p['net'],'verifiedNetAdditions':p.get('net'),'estimatedNetLow':lo,'estimatedNetHigh':hi,'affordabilityRestricted':p.get('restricted'),'existingScenarioEligibility':p.get('scenarioUnits',0)>0 and group=='verified-active','revisedScenarioEligibility':group in ('verified-active','expanded-gross-as-net-estimate'),'scenarioGroup':group,'decision':decision,'reason':reason,'confidence':confidence,'supportingSources':source})
out=ROOT/'research/housing_eligibility_audit.tsv'
with out.open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
summary={'snapshot':h['snapshot'],'projectsAudited':len(rows),'verifiedSites':sum(r['scenarioGroup']=='verified-active' for r in rows),'verifiedNetHomes':sum(p['scenarioUnits'] for p in h['projects'] if p.get('scenarioGroup')=='verified-active'),'expandedEstimateSites':sum(r['scenarioGroup']=='expanded-gross-as-net-estimate' for r in rows),'expandedGrossAsNetHighCaseHomes':sum(r['estimatedNetHigh'] for r in rows if r['scenarioGroup']=='expanded-gross-as-net-estimate'),'uncertainDashboardAggregateGap':h['dashboard']['cards']['active']-h['dashboard']['mappedActiveUnits'],'matchedActiveDashboardUnits':h['dashboard']['mappedActiveUnits'],'activeDashboardUnits':h['dashboard']['cards']['active'],'activeMatchedShare':h['dashboard']['activeCoverage'],'excludedSites':sum(not r['revisedScenarioEligibility'] for r in rows),'exclusionsByStatus':{k:sum(r['status']==k and not r['revisedScenarioEligibility'] for r in rows) for k in sorted({r['status'] for r in rows})},'expandedNetBound':'0–463; high case assumes no replacement dwellings for two dashboard-only active proposals; prior residential stock is not documented'}
(ROOT/'research/housing_eligibility_audit.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
