"""Retain regional LODES earnings shares for synthetic mover weighting."""
import json
import pandas as pd
from prepare_commutes import EXPANDED_REGION
from acquire_data import CACHE, ROOT


def main():
    left, bottom, right, top = EXPANDED_REGION
    blocks = pd.read_csv(CACHE/'xwalk.gz', usecols=['tabblk2020','stplc','blklatdd','blklondd'],
                         dtype={'tabblk2020':str,'stplc':str})
    blocks = blocks[blocks.blklondd.between(left+.009,right-.009) & blocks.blklatdd.between(bottom+.009,top-.009)]
    zones = dict(zip(blocks.tabblk2020,blocks.tabblk2020.str[:11]+blocks.stplc.eq('0655282').map({True:'P', False:''})))
    totals = {}
    for part in pd.read_csv(CACHE/'main24.gz', chunksize=350000, dtype={'h_geocode':str,'w_geocode':str},
                            usecols=['h_geocode','w_geocode','SE01','SE02','SE03']):
        part['home'] = part.h_geocode.map(zones)
        part['job'] = part.w_geocode.map(zones)
        for pair, counts in part.groupby(['home','job'])[['SE01','SE02','SE03']].sum().iterrows():
            previous = totals.get(pair,(0,0,0))
            totals[pair] = tuple(a+int(b) for a,b in zip(previous,counts))
    # Earnings mix by workplace and optionally original home is not individual income.
    # Store the small workplace marginal instead of publishing sparse new OD cells.
    workplaces = {}
    for (_,work), row in totals.items():
        workplaces[work] = [a+b for a,b in zip(workplaces.get(work,[0,0,0]),row)]
    (ROOT/'data/processed/relocation-workplace-earnings.json').write_text(json.dumps(workplaces,separators=(',',':'))+'\n')


if __name__=='__main__':
    main()
