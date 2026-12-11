import json,collections,sys
sys.path.insert(0,'.')
from ubt import finishes as F
E=json.load(open('out/model.json'))['elements']
R={e['id']:e for e in E if e['type']=='room'}
seat=collections.Counter(); kinds=collections.Counter()
for e in E:
    if e['type']=='furniture':
        kinds[e['meta']['kind']]+=1
        if e['meta'].get('room') and e['meta']['kind']!='lecturer desk': seat[e['meta']['room']]+=e['meta'].get('seats',0)
print(dict(kinds))
for k,(zs,lv,ts,(lo,hi),src) in F.CAPACITY.items():
    s=sum(seat[r] for r,e in R.items() if e['zone'] in zs and e['level']==lv and e['meta']['rtype'] in ts)
    print(k,s,(lo,hi))
for r,e in R.items():
    if seat[r]: print(' ',e['level'],e['meta']['name'],seat[r])
