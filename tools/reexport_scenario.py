"""Re-export already completed SUMO outputs without running SUMO again."""
import argparse
from export_traffic import export_run
from run_simulations import CONFIG,PROCESSED,build_baseline,housing_changes,load_network
from prepare_network import WORK

p=argparse.ArgumentParser();p.add_argument('work_name',help='For example matched-am-100');a=p.parse_args()
name=a.work_name.removeprefix('matched-');period=name.split('-')[0];evening=period=='pm';expanded='-expanded-' in name
parts=name.split('-');pct=int(parts[-1]);net,allowed=load_network('region')
baseline,zones=build_baseline(net,allowed,evening,True)
allocation={'units':0,'occupied':0,'residents':0,'projects':[],'changes':{},'scope':'existing housing'}
rows=baseline
if pct:rows,allocation=housing_changes(baseline,zones,net,allowed,pct/100,evening,expanded)
output=PROCESSED/'high-fidelity'
export_run(WORK/a.work_name,allocation,CONFIG,len(rows),None,output)
