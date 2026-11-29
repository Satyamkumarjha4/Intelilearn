import re, json, pathlib
FE=pathlib.Path("/home/satyamkumarjha/WebDev/Lesson Crafter/frontend")
files=["lib/auth-api.ts","lib/lessons-api.ts","lib/quizzes-api.ts","lib/credits/credits-api.ts","lib/payments/payments-api.ts","lib/console-api.ts",
       "components/use-profile.ts","components/use-profile-options.ts","components/auth-provider.tsx","components/profile/profile-editor.tsx","app/onboarding/onboarding-view.tsx","lib/topic-suggestions.ts","lib/sign-in-providers.ts","lib/api.ts","lib/landing/public-landing.ts","lib/run-events.ts","lib/session-probe.ts"]
rows=[]
def norm(p):
    p=re.sub(r"\$\{[^}]*\}", "{}", p)
    p=p.split("?")[0]
    return p
for f in files:
    lines=(FE/f).read_text().splitlines()
    for i,l in enumerate(lines,1):
        m=re.search(r'(?:this\.client\.request|apiClient\.request|\.request|this\.get|this\.send)(?:<[^>]*>)?\(\s*(?:"(GET|POST|PUT|PATCH|DELETE)",\s*)?(["`])(/[^"`]*)\2', l)
        if not m: 
            m2=re.search(r'(FEATURE)',l)
            continue
        method=m.group(1); path=norm(m.group(3))
        # method may be in options on this or next 2 lines
        if not method:
            ctx=" ".join(lines[i-1:i+3])
            mm=re.search(r'method: "(GET|POST|PUT|PATCH|DELETE)"',ctx); method=mm.group(1) if mm else ("GET" if "this.get" in l else None)
        if "this.get" in l: method="GET"
        rows.append((f,i,method or "GET",path))
for r in rows: print(r)
print(len(rows))
