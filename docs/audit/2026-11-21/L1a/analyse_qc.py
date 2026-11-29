"""Host side: metrics over an export (export_live.py) + progress.jsonl. Prints a table and writes analysis JSON."""
import json, sys, collections, pathlib
ex = json.load(open(sys.argv[1]))
prog = [json.loads(l) for l in open(pathlib.Path(__file__).parent / "live" / "progress.jsonl") if '"event": "run"' in l]
calls_by_lesson = collections.defaultdict(list)
for c in ex["calls"]:
    if c["lesson_id"]: calls_by_lesson[c["lesson_id"]].append(c)
lessons = {l["id"]: l for l in ex["lessons"]}
CAP = {"diagnostic.generate": 4500, "lesson.plan": 5000, "diagnostic.review": 3400, "learner.assess": 4400, "prerequisites.plan": 5100}
pos = collections.Counter(); longest = 0; nq = 0; rows = []
for p in prog:
    lid = p["lesson_id"]; cs = calls_by_lesson[lid]; l = lessons.get(lid, {})
    diag = [c for c in cs if c["node_key"] == "diagnostic.generate"]
    full = [c for c in diag if (c["output_tokens"] or 0) >= 1500 or c["status"] != "ok"]
    rep = [c for c in diag if c["status"] == "ok" and (c["output_tokens"] or 0) < 1500]
    cut = [c for c in cs if c["node_key"] in CAP and (c["output_tokens"] or 0) >= 0.98 * CAP[c["node_key"]]]
    jvf = [c for c in cs if "json_validate_failed" in (c["error"] or "")]
    r429 = [c for c in cs if "429" in (c["error"] or "") or "rate limit" in (c["error"] or "").lower()]
    rej = [c["rejection"][:200] for c in cs if c["rejection"]]
    review = [c for c in cs if c["node_key"] == "diagnostic.review"]
    tok = collections.Counter()
    for c in cs: tok[c["model_name"]] += (c["input_tokens"] or 0) + (c["output_tokens"] or 0)
    qs = l.get("diagnostic") or []
    pre = ((l.get("bundle") or {}).get("prerequisite_questions") or []) if isinstance(l.get("bundle"), dict) else []
    for q in qs + pre:
        if "correct_index" in q and q.get("options"):
            nq += 1; pos[q["correct_index"]] += 1
            lens = [len(o) for o in q["options"]]
            if lens[q["correct_index"]] == max(lens) and lens.count(max(lens)) == 1: longest += 1
    rows.append({"run": p["run"], "topic": p["topic"], "grade": p["profile"]["grade_or_year"], "lang": p["profile"]["preferred_language"],
                 "stage": p["stage"], "secs": p["secs"], "diag_full_calls": len(full), "repairs": len(rep), "review_calls": len(review),
                 "first_pass": len(full) == 1 and not rej, "cut": [(c["node_key"], c["output_tokens"], c["status"]) for c in cut],
                 "json_validate_failed": len(jvf), "r429": len(r429), "rejections": rej, "tokens": dict(tok),
                 "max_out": max([c["output_tokens"] or 0 for c in diag] or [0]), "error": p["error"][:200]})
for r in rows:
    print(f'{r["run"]:7} {r["lang"]} {r["grade"]:8} {r["stage"]:20} {r["secs"]:4}s full={r["diag_full_calls"]} rep={r["repairs"]} maxout={r["max_out"]} cut={len(r["cut"])} jvf={r["json_validate_failed"]} 429={r["r429"]} tok={r["tokens"]} rej={[x[:90] for x in r["rejections"]]}')
print("correct_index distribution", dict(sorted(pos.items())), "n", nq, "right option uniquely longest:", longest, f"({100*longest/max(nq,1):.0f}%)")
json.dump({"rows": rows, "positions": pos, "n": nq, "longest": longest}, open(pathlib.Path(sys.argv[1]).with_suffix(".analysis.json"), "w"), ensure_ascii=False, indent=1, default=str)
