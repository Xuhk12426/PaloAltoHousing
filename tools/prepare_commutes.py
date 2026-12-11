"""Aggregate 2024 Census LODES links to regional travel zones."""
from collections import Counter
import argparse
import json
import pandas as pd
from acquire_data import CACHE, ROOT
from prepare_network import REGION

# Extends the original boundaries enough to include complete South Bay approaches.
EXPANDED_REGION=(-122.40,37.17,-121.72,37.64)


def prepare(region=REGION, filename='commutes.json'):
    xwalk=pd.read_csv(CACHE/'xwalk.gz',dtype={'tabblk2020':str,'stplc':str},
        usecols=['tabblk2020','stplc','stplcname','blklatdd','blklondd'])
    xwalk['pa']=xwalk.stplc.eq('0655282')
    x,y,z,w=region
    inside=xwalk.blklondd.between(x+.009,z-.009)&xwalk.blklatdd.between(y+.009,w-.009)
    xwalk['zone']=xwalk.tabblk2020.str[:11] + xwalk.pa.map({True:'P',False:''})
    xwalk.loc[~inside,'zone']='OUT'
    # External California job links are assigned to directionally placed gateways.
    if tuple(region)==tuple(REGION):
        west=xwalk.blklondd.lt(-122.19);east=xwalk.blklondd.gt(-122.01)
        north=xwalk.blklatdd.gt(37.47);south=xwalk.blklatdd.lt(37.35)
    else:
        west=xwalk.blklondd.lt(x+(z-x)*.30)
        east=xwalk.blklondd.gt(z-(z-x)*.30)
        north=xwalk.blklatdd.gt(y+(w-y)*.72)
        south=xwalk.blklatdd.lt(y+(w-y)*.28)
    xwalk.loc[~inside&west&north,'zone']='NW'
    xwalk.loc[~inside&east&north,'zone']='NE'
    xwalk.loc[~inside&south&~east,'zone']='SW'
    xwalk.loc[~inside&south&east,'zone']='SE'
    xwalk.loc[~inside&xwalk.zone.eq('OUT')&xwalk.blklatdd.ge((y+w)/2),'zone']='NW'
    xwalk.loc[xwalk.zone.eq('OUT'),'zone']='SE'
    zone_by_block=xwalk.set_index('tabblk2020').zone
    inside_ids=set(xwalk.loc[inside,'tabblk2020'])
    pa_ids=set(xwalk.loc[xwalk.pa,'tabblk2020'])
    ztab=xwalk.loc[inside].groupby('zone')[['blklondd','blklatdd']].mean()
    zones={k:[round(v.blklondd,6),round(v.blklatdd,6)] for k,v in ztab.iterrows()}
    flows=Counter()
    groups={k:Counter() for k in ('Local jobs','Inbound jobs','Outbound jobs')}
    homes=Counter()
    for name in ('main24.gz','aux24.gz'):
        for chunk in pd.read_csv(CACHE/name,compression='gzip',chunksize=350000,
                dtype={'w_geocode':str,'h_geocode':str},
                usecols=['w_geocode','h_geocode','S000','SE01','SE02','SE03']):
            work_pa=chunk.w_geocode.isin(pa_ids)
            home_pa=chunk.h_geocode.isin(pa_ids)
            for key, mask in (('Local jobs',work_pa&home_pa),
                              ('Inbound jobs',work_pa&~home_pa),
                              ('Outbound jobs',~work_pa&home_pa)):
                groups[key].update(chunk.loc[mask,['S000','SE01','SE02','SE03']].sum().to_dict())
            if name=='aux24.gz':
                continue
            relevant=chunk.loc[chunk.w_geocode.isin(inside_ids)|chunk.h_geocode.isin(inside_ids)].copy()
            relevant['a']=relevant.h_geocode.map(zone_by_block)
            relevant['b']=relevant.w_geocode.map(zone_by_block)
            flows.update(relevant.groupby(['a','b']).S000.sum().to_dict())
            homes.update(chunk.loc[work_pa&~home_pa].groupby(chunk.h_geocode.str[:5]).S000.sum().to_dict())
    out={'zones':zones,'flows':[[a,b,n] for (a,b),n in sorted(flows.items())],
         'groups':{k:dict(v) for k,v in groups.items()},'homeCounties':homes,'year':2024,
         'extent':list(region),
         'geographyMethod':'Census tract home/work centroids; outside-region trip ends assigned to directional gateway zones.'}
    path=ROOT/'data/processed'/filename
    path.write_text(json.dumps(out,separators=(',',':')))
    print({k:dict(v) for k,v in groups.items()},len(zones),len(flows),path,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--expanded',action='store_true')
    args=parser.parse_args()
    prepare(EXPANDED_REGION,'commutes-expanded.json') if args.expanded else prepare()
