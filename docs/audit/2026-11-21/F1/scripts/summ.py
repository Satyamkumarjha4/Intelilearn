import json,sys
for f in sys.argv[1:]:
  for l in open(f):
    d=json.loads(l); res=d['results']
    ax=res.get('axe')
    axs=','.join(f"{v['id']}:{v['n']}" for v in ax) if isinstance(ax,list) else str(ax)
    parts=[]
    for w in ('360','768','1440'):
      r=res.get(w)
      if not r: continue
      if 'error' in r: parts.append(f"{w}:ERR"); continue
      parts.append(f"{w}:ovf{r['overflow']} s{r['small']} t{r['tiny']}"+(f" B{r['banned']}" if r['banned'] else '')+(f" noalt{len(r['imgsNoAlt'])}" if r['imgsNoAlt'] else ''))
    print(f"{d['route']} | {d['state']} | {d['persona']} | {' '.join(parts)} | axe {axs}")
