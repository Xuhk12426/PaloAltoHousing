"""Summarize an expanded no-FCD SUMO run; no calibration is implied."""
import argparse,json,re,xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--scheduled',type=int,required=True);a=p.parse_args();root=a.directory
inserted=set();arrived=0;travel=0
for _,e in ET.iterparse(root/'trips-out.xml',events=['end']):
 if e.tag=='tripinfo':
  if float(e.get('depart','-1'))>=0:inserted.add(e.get('id'))
  if float(e.get('arrival','-1'))>=0:arrived+=1;travel+=float(e.get('duration'))
  e.clear()
queued=Counter();routed=0
for _,e in ET.iterparse(root/'routes.xml',events=['end']):
 if e.tag=='vehicle':
  routed+=1
  if e.get('id') not in inserted:queued[e.find('route').get('edges').split()[0]]+=1
  e.clear()
seconds=distance=0
for _,e in ET.iterparse(root/'edges.xml',events=['end']):
 if e.tag=='edge':
  s=float(e.get('sampledSeconds','0'));seconds+=s;distance+=s*float(e.get('speed','0'));e.clear()
teleports=len(re.findall('Teleporting vehicle',(root/'sumo.log').read_text()))
out={'scheduled':a.scheduled,'routed':routed,'routingFailures':a.scheduled-routed,'inserted':len(inserted),'neverInserted':routed-len(inserted),'neverInsertedPctOfScheduled':100*(routed-len(inserted))/a.scheduled,'completed':arrived,'unfinished':len(inserted)-arrived,'teleports':teleports,'meanCompletedTripMinutes':travel/max(1,arrived)/60,'measurementVehicleMiles':distance/1609.344,'measurementVehicleHours':seconds/3600,'measurementMeanMph':distance/max(1,seconds)*2.236936,'queueOrigins':queued.most_common(),'limitation':'Edge metrics cover configured measurement window; completed trip time covers all completed trips in the run. Teleports are counted from SUMO log. Uncalibrated model.'}
(root/'diagnostic-summary.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='queueOrigins'},indent=2))
