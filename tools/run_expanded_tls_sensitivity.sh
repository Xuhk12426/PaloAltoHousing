#!/bin/bash
# Paired sensitivity only: same network, saved routes, seed and window;
# green-split travel-time penalty set to zero to inspect SUMO's short-edge warning.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
dir="$PWD/simulation/work/expanded-tls-sensitivity"
mkdir -p "$dir"
cp simulation/work/expanded-am-0/measures.add.xml "$dir/measures.add.xml"
sumo -n "$PWD/simulation/work/expanded.net.xml.gz" -r "$PWD/simulation/work/expanded-am-0/routes.xml" -a "$dir/measures.add.xml" --begin 0 --end 9900 --seed 367 --no-step-log true --time-to-teleport 600 --max-depart-delay -1 --tripinfo-output "$dir/trips-out.xml" --tripinfo-output.write-unfinished true --summary-output "$dir/summary.xml" --summary-output.period 60 --device.fcd.probability 0 --device.fcd.deterministic true --device.fcd.period 15 --fcd-output "$dir/vehicles.xml.gz" --fcd-output.geo true --fcd-output.attributes id,x,y --precision.geo 6 --mesosim true --meso-interpolate-pos true --meso-junction-control true --meso-junction-control.limited true --meso-tls-penalty 0 > "$dir/sumo.log" 2>&1
