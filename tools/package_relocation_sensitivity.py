"""Publish matched, no-playback morning diagnostics with reproducible arithmetic."""
import argparse
import json
from pathlib import Path

from expanded_release import DATA, ROOT, read
from export_traffic import put

CASES=('low','high','observed-window')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=ROOT/'simulation/work/reconciled-sensitivity')
    args=parser.parse_args()
    playback=DATA/'expanded-playback'
    base=read(playback/'am-0.json')['metrics']
    central=read(playback/'am-reconciled-100.json')
    output={}
    for case in CASES:
        source=args.source/f'am-relocation-{case}.json'
        if not source.exists():
            source=ROOT/'research/diagnostics/reconciled-sensitivity'/source.name
        run=read(source)
        m=run['metrics']
        a=run['allocation']
        settings=run['settings']
        if settings['sampleProbability']!=0 or settings['mesoTlsPenalty']!=0 or settings['seed']!=367:
            raise ValueError(f'Unexpected simulator settings for {case}')
        if [settings[k] for k in ('warmup','windowEnd','interval')]!=[1800,9000,900]:
            raise ValueError(f'Unexpected measurement window for {case}')
        planned=base['scheduled']-a['changes']['workCarTripsModeShifted']
        if m['scheduled']!=planned or a['units']!=central['allocation']['units']:
            raise ValueError(f'Unpaired housing or scheduled vehicles in {case}')
        if m['routed']+m['routingFailures']!=m['scheduled'] or m['departed']+m['neverInserted']!=m['routed'] or m['arrived']+m['unfinished']!=m['departed']:
            raise ValueError(f'Unbalanced trip counts in {case}')
        run['relativeToBaseline']={key:round(100*(m[key]/base[key]-1),3) for key in ('vmt','vht')}
        output[case]=run
        print(case,m,run['relativeToBaseline'],flush=True)
    put(DATA/'relocation-sensitivity.json',output)


if __name__=='__main__':
    main()
