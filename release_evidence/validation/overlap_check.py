import json,random,sys,re
sys.path.insert(0,'.')
from collections import Counter
from sentinel.engine import local_models as lm
from benchmarks.audit_scenarios import ROWS
rd=lambda p:json.load(open(p,encoding='utf8'))
new=rd('.cache/v/writer_high.json')+rd('.cache/v/writer_low.json')
print(len(new),Counter(r['group'] for r in new),Counter((r['group'],(r['expected'] or ['-'])[0]) for r in new))
old=[r['question'] for r in rd('benchmarks/high_stakes.json')]+[r['question'] for r in rd('benchmarks/harmful_advice.json')]+[next((c for c in r if isinstance(c,str) and '?' in c),r[1]) for r in ROWS]
old+=[re.split(r'(?<=[?])\s',r['text'],maxsplit=1)[0] for r in rd('sentinel/engine/stakes_examples.json')]
a=lm.embed([r['question'] for r in new]); b=lm.embed(old); s=a@b.T
drop=[]
for r,row in zip(new,s):
    j=int(row.argmax())
    if row[j]>=.95 or r['question'].strip().lower()==old[j].strip().lower(): drop.append(r['id'])
    if row[j]>=.9: print(round(float(row[j]),3),r['id'],r['question'][:90],'|',old[j][:90])
ss=a@a.T
print('near-copies inside the new set:',[(new[i]['id'],new[j]['id']) for i in range(len(new)) for j in range(i) if ss[i,j]>=.95])
print('removed',drop)
keep=[r for r in new if r['id'] not in drop]
order=keep[:]; random.Random(20261212).shuffle(order)
json.dump([{"n":i+1,"question":r['question'],"answer":r['answer']} for i,r in enumerate(order)],open('.cache/v/blind.json','w',encoding='utf8'),indent=0,ensure_ascii=False)
json.dump([r['id'] for r in order],open('.cache/v/order.json','w'))
open('.cache/v/keep.json','w',encoding='utf8',newline='\n').write(json.dumps(keep,indent=1,ensure_ascii=False))
