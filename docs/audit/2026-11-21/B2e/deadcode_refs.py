"""B2e: a manual stand-in for `vulture` (which could not be run: the sandbox refused `uvx`). For every class, function
and method defined in backend/{core,config,marketing,onboarding}, count identifier tokens with that name in backend/
(source) and in tests/. A name that appears only at its definition is a dead-code candidate; every candidate is then
read by hand (framework hooks, DRF/Django attributes and dunder methods are not dead)."""
import ast, collections, io, pathlib, re, tokenize

roots = ["backend/core", "backend/config", "backend/marketing", "backend/onboarding"]
files = [p for r in roots for p in pathlib.Path(r).rglob("*.py") if "migrations" not in p.parts]

def tokens(text):
    c = collections.Counter()
    for m in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", text):
        c[m.group(0)] += 1
    return c

src, tst = collections.Counter(), collections.Counter()
for p in pathlib.Path("backend").rglob("*.py"):
    if "migrations" not in p.parts:
        src += tokens(p.read_text())
for p in pathlib.Path("tests").rglob("*.py"):
    tst += tokens(p.read_text())
# non-python references: docs and frontend are not searched (a URL route or a command name is checked by hand)
rows = []
for f in files:
    tree = ast.parse(f.read_text())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            n = node.name
            if n.startswith("__"):
                continue
            if src[n] <= 1:
                rows.append((str(f), node.lineno, type(node).__name__[:5], n, src[n] - 1, tst[n]))
for r in sorted(rows):
    print("%-52s %4d %-6s %-34s other_refs_in_backend=%d refs_in_tests=%d" % r)
print(len(rows), "names with no other reference in backend/")
