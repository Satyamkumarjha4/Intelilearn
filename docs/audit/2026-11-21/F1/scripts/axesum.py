# Summarise axe violations across every captured state (one axe run per state, at 360 px).
import json, glob, collections
rules = collections.defaultdict(lambda: {"states": 0, "nodes": 0, "impact": "", "ex": []})
states = 0
for f in sorted(glob.glob("checks-*.jsonl")):
    for line in open(f):
        d = json.loads(line)
        ax = d["results"].get("axe")
        if not isinstance(ax, list):
            continue
        states += 1
        for v in ax:
            r = rules[v["id"]]
            r["states"] += 1; r["nodes"] += v["n"]; r["impact"] = v["impact"]
            if len(r["ex"]) < 3:
                r["ex"].append(f'{d["route"]} {d["state"]}: {v["ex"][0]["h"][:90]}')
print(f"states scanned: {states}")
for k, r in sorted(rules.items(), key=lambda kv: -kv[1]["nodes"]):
    print(f'{k} | {r["impact"]} | states {r["states"]} | nodes {r["nodes"]}')
    for e in r["ex"]:
        print("    ", e)
