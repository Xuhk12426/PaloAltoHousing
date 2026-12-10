"""Aggregate publicly disclosed LODES job links to approximate travel zones."""
from collections import Counter
import json
import pandas as pd
from acquire_data import CACHE, ROOT
from prepare_network import REGION

xwalk=pd.read_csv(CACHE/'xwalk.gz',dtype={'tabblk2020':str,'stplc':str},usecols=['tabblk2020','stplc','stplcname','blklatdd','blklondd'])
xwalk['pa']=xwalk.stplc.eq('0655282')
x,y,z,w=REGION
inside=xwalk.blklondd.between(x+.009,z-.009)&xwalk.blklatdd.between(y+.009,w-.009)
xwalk['zone']=xwalk.tabblk2020.str[:11] + xwalk.pa.map({True:'P',False:''})
xwalk.loc[~inside,'zone']='OUT'
# External California job links use an approximate directional portal.
west=xwalk.blklondd.lt(-122.19)
east=xwalk.blklondd.gt(-122.01)
north=xwalk.blklatdd.gt(37.47)
south=xwalk.blklatdd.lt(37.35)
xwalk.loc[~inside&west&north,'zone']='NW'
xwalk.loc[~inside&east&north,'zone']='NE'
xwalk.loc[~inside&south&~east,'zone']='SW'
xwalk.loc[~inside&south&east,'zone']='SE'
xwalk.loc[~inside&xwalk.zone.eq('OUT')&xwalk.blklatdd.ge(37.41),'zone']='NW'
xwalk.loc[xwalk.zone.eq('OUT'),'zone']='SE'
zone_by_block=xwalk.set_index('tabblk2020').zone
inside_ids=set(xwalk.loc[inside,'tabblk2020'])
pa_ids=set(xwalk.loc[xwalk.pa,'tabblk2020'])
zones=xwalk.loc[inside].groupby('zone')[['blklondd','blklatdd']].mean()
zones={k:[round(v.blklondd,6),round(v.blklatdd,6)] for k,v in zones.iterrows()}
flows=Counter()
groups={k:Counter() for k in ('Local jobs','Inbound jobs','Outbound jobs')}
homes=Counter()
for name in ('main24.gz','aux24.gz'):
 for chunk in pd.read_csv(CACHE/name,compression='gzip',chunksize=350000,dtype={'w_geocode':str,'h_geocode':str},usecols=['w_geocode','h_geocode','S000','SE01','SE02','SE03']):
    work_pa=chunk.w_geocode.isin(pa_ids)
    home_pa=chunk.h_geocode.isin(pa_ids)
    for key, f in (('Local jobs',work_pa&home_pa),('Inbound jobs',work_pa&~home_pa),('Outbound jobs',~work_pa&home_pa)):
        groups[key].update(chunk.loc[f,['S000','SE01','SE02','SE03']].sum().to_dict())
    if name=='aux24.gz': continue
    f=chunk.w_geocode.isin(inside_ids)|chunk.h_geocode.isin(inside_ids)
    relevant=chunk.loc[f].copy()
    relevant['a']=relevant.h_geocode.map(zone_by_block)
    relevant['b']=relevant.w_geocode.map(zone_by_block)
    # Aggregate small adjacent zones to a common tract reference only; retain Palo Alto designation.
    flows.update(relevant.groupby(['a','b']).S000.sum().to_dict())
    homes.update(chunk.loc[work_pa&~home_pa].groupby(chunk.h_geocode.str[:5]).S000.sum().to_dict())
out={'zones':zones,'flows':[[a,b,n] for (a,b),n in sorted(flows.items())],
     'groups':{k:dict(v) for k,v in groups.items()},'homeCounties':homes,'year':2024}
path=ROOT/'data/processed/commutes.json'
path.write_text(json.dumps(out,separators=(',',':')))
print({k:dict(v) for k,v in groups.items()},len(zones),len(flows))
