import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from resumable_routes import route_pairs

FAKE='''#!/usr/bin/env python3
import sys,xml.etree.ElementTree as E
if '--version' in sys.argv: print('fake SUMO 1');raise SystemExit
args=sys.argv; r=E.parse(args[args.index('-r')+1]).getroot(); out=E.Element('routes')
for t in r.findall('trip'):
 v=E.SubElement(out,'vehicle',id=t.get('id'));E.SubElement(v,'route',edges=t.get('from')+' '+t.get('to'))
E.ElementTree(out).write(args[args.index('-o')+1])
'''
class CacheTests(unittest.TestCase):
 def test_resume_and_accounting(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);work=p/'run';work.mkdir();net=p/'net';net.write_text('network')
   binary=p/'duarouter';binary.write_text(FAKE);binary.chmod(0o755)
   rows=[[0,'a','b'],[1,'a','b'],[2,'c','d']]
   with patch.dict(os.environ,{'PATH':str(p)+os.pathsep+os.environ['PATH']}):
    route_pairs(work,net,rows,367,batch_size=1)
    binary.write_text('#!/bin/sh\nif [ "$1" = "--version" ]; then echo fake SUMO 1; else exit 2; fi\n');binary.chmod(0o755)
    route_pairs(work,net,rows,367,batch_size=1)
   import json,xml.etree.ElementTree as E
   self.assertEqual(len(E.parse(work/'routes.xml').getroot().findall('vehicle')),3)
   self.assertEqual(json.loads((work/'routing-accounting.json').read_text())['routingFailures'],0)
if __name__=='__main__':unittest.main()
