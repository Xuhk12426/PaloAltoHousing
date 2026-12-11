"""Summarize and audit an expanded diagnostic once its runner finishes."""
import argparse,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--pid',type=int,required=True);p.add_argument('--scheduled',type=int,required=True);a=p.parse_args()
while True:
 try:
  status=Path(f'/proc/{a.pid}/status').read_text()
  if '\nState:\tZ' in status:break
 except FileNotFoundError:break
 time.sleep(30)
root=Path('simulation/work/expanded-am-0')
required=['summary.xml','trips-out.xml','edges.xml','routes.xml','routing-accounting.json']
if not all((root/x).exists() for x in required):
 print('Runner ended before producing all diagnostic outputs; inspect routing cache and logs.',flush=True);raise SystemExit(1)
subprocess.run(['.venv/bin/python','tools/summarize_expanded_diagnostic.py',str(root),'--scheduled',str(a.scheduled)],check=True)
subprocess.run(['.venv/bin/python','tools/audit_route_lanes.py','simulation/work/expanded.net.xml.gz','simulation/work/route-cache/e907a773ba0db56e67e5a05d991fcbf93fd7c11a37ed4dccba1c25c5af51c449/routes.sqlite3','--output',str(root/'lane-audit.json')],check=True)
print('Diagnostic summary and lane audit completed; observed calibration remains outstanding.',flush=True)
