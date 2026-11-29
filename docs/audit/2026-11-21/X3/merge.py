import json,re
d=json.load(open('X3/findings.json'))
def norm(s):
    s=s.replace('*','').strip()
    m=re.match(r'(Critical|High|Medium|Low|Info|None)',s)
    v=m.group(1) if m else '?'
    return 'Info' if v=='None' else v
orig={k:norm(v['sev']) for k,v in d.items()}
# skeptic final severities (V1-V4)
final={
 'B3b-001':'Critical','B3b-002':'High','B2b-001':'High','B3a-001':'High','B3d-001':'High',
 'B1i-001':'High','B3d-002':'High','B3d-004':'High','B3e-005':'Medium','B3a-002':'Medium','B3e-001':'Medium',
 'F2c-004':'Medium','B4-004':'Medium',
 'B3f-001':'Medium','B3g-001':'High','B1j-001':'Medium','F3-004':'Medium','B1e-001':'Medium','B4-001':'High',
 'B4-002':'Medium','B4-005':'High','B4-006':'Medium','B4-008':'Medium','B4-011':'Medium','D1-001':'High',
 'D1-002':'Medium','D1-009':'High','F1-024':'High','F2a-001':'Medium','F2c-001':'High','F2f-001':'High',
 'L1a-016':'High','L1a-002':'Medium','L1a-005':'Medium','B1c-014':'Medium',
 'B3g-004':'Medium','L1a-009':'Low','L1a-003':'Low','L1a-017':'Medium','B2c-005':'Medium',
}
vsource={k:'V' for k in final}
# merges: dup -> canonical
merge={
 # user-named
 'B1g-003':'B3b-001','B3f-010':'B3b-001',
 'B3e-002':'B3d-002','B1g-028':'B3d-002','B1g-009':'B3d-002','B1i-004':'B3d-002',
 'X1-001':'B1i-001','L1a-014':'B1i-001',
 'B2d-001':'F2a-001','F3-001':'F2a-001',
 'B1j-002':'B3g-001','B4-007':'B3g-001',
 'B2e-004':'B3a-002',
 'B1b-001':'B2b-001','B3b-003':'B2b-001',
 'B1g-001':'B3d-001','B1a-024':'B3d-001',
 'B1i-014':'L1a-017',
 'B2e-010':'B1e-001',
 'B1j-001':'B3g-002',
 # X3 dedupe (same root cause, no V verdict; conservative severity kept on canonical)
 'B1e-006':'B3e-005','B1g-017':'B3d-004','B2d-016':'B3a-007',
 'F2f-002':'B3g-008','X2-003':'F2f-006','F2a-006':'F3-002','F2a-010':'F3-008','F2a-016':'F3-003',
 'F3-007':'B4-001','F2a-003':'X1-003',
 'B3d-006':'B1a-008','B1c-008':'B1a-008','B3e-010':'B1a-008',
 'B1a-011':'B2a-003','B2d-002':'B4-015','B1j-005':'B3g-005','B3g-009':'B1j-003',
 'B2f-011':'B3f-003','B3g-010':'B3f-003','B1c-003':'B2f-003','F2e-008':'B2f-003',
 'F2d-008':'B2f-005','B2f-008':'B1f-006','B3d-009':'B2g-002','B3a-008':'B4-017',
 'B1g-033':'B4-016','B3b-005':'B4-010','B2d-013':'B1d-001','B3a-018':'B2d-007',
 'B2d-012':'B2e-009','B2a-014':'B2e-009','B2c-016':'B2e-002','L1a-006':'B2c-005',
 'B2c-003':'B1c-015',
}
rank={'Critical':0,'High':1,'Medium':2,'Low':3,'Info':4,'?':5}
cur={k:final.get(k,orig[k]) for k in d}
# conservative pick for X3 merges with no V verdict: canonical takes the higher of the group (if no V on canonical)
groups={}
for dup,can in merge.items(): groups.setdefault(can,[]).append(dup)
notes=[]
for can,dups in groups.items():
    if can in final: continue
    best=min([cur[can]]+[cur[x] for x in dups if x not in final],key=lambda s:rank[s])
    if best!=cur[can]: notes.append(f'{can}: {cur[can]} -> {best} (conservative, from merged {dups})'); cur[can]=best
canon=[k for k in d if k not in merge]
fam=lambda k: re.match(r'([A-Z]+\d?)',k).group(1) if not k.startswith('L1a') else 'L1a'
from collections import Counter,defaultdict
tot=Counter(cur[k] for k in canon)
per=defaultdict(Counter)
for k in canon: per[fam(k)][cur[k]]+=1
print('notes',notes)
print('raw',len(d),'merged away',len(merge),'canonical',len(canon))
print('total',dict(tot))
for f in sorted(per): print(f,dict(per[f]))
print('orig totals',Counter(orig.values()))
json.dump(dict(cur=cur,merge=merge,groups=groups,canon=canon,final=final,orig=orig),open('X3/merged.json','w'),indent=1)
for s in ['Critical','High']:
    print(s,[k for k in canon if cur[k]==s])
print('unknown',[k for k in canon if cur[k]=='?'])
