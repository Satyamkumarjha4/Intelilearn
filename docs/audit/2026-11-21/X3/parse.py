import re,sys,json,glob
out={}
files=[f for f in sorted(glob.glob('*.md')) if re.match(r'(B\d|F\d|L1a|X1|X2|D1)',f)]
for f in files:
    t=open(f,encoding='utf-8').read().split('\n')
    i=0
    while i<len(t):
        m=re.match(r'^#{2,4}\s+([A-Z][0-9A-Za-z]*-\d{3})\s*[—:\-–]+\s*(.*)',t[i])
        if m:
            fid,title=m.group(1),m.group(2)
            j=i+1; body=[]
            while j<len(t) and not re.match(r'^#{1,4}\s',t[j]): body.append(t[j]); j+=1
            txt='\n'.join(body)
            def field(name):
                mm=re.search(r'^\s*-\s*\**'+name+r'\**[^:]*:\s*(.*?)(?=^\s*-\s*\**(?:Severity|Confidence|Category|Where|Evidence|Impact|Recommended fix|Fix size|Related)\b|\Z)',txt,re.S|re.M)
                return mm.group(1).strip() if mm else ''
            if fid not in out:
                out[fid]=dict(file=f,title=title,sev=field('Severity'),where=field('Where'),impact=field('Impact'),fix=field('Recommended fix'),size=field('Fix size'),conf=field('Confidence'),related=field('Related'))
            i=j
        else: i+=1
json.dump(out,open('X3/findings.json','w'),indent=1,ensure_ascii=False)
print(len(out))
