"""Tiny TypeScript type-alias parser + structural conformance checker (X1). Reads the frontend's hand-written API types
and checks a live JSON value against one of them. Reports: required key missing, wrong primitive, null where the type has
no null, literal/enum value not in the union, array/tuple shape, and (as "extra") keys the type does not declare."""
import re, json, pathlib

FE = pathlib.Path("/home/satyamkumarjha/WebDev/Lesson Crafter/frontend")
FILES = ["lib/types.ts", "lib/credits/types.ts", "lib/payments/types.ts", "lib/console-credits/types.ts",
         "lib/console-signin/types.ts", "lib/console-testimonials/types.ts", "lib/landing/types.ts", "lib/captcha.ts"]


def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r"(?m)(^|[^:\"'`])//.*$", r"\1", s)
    return s


TOK = re.compile(r'\s*(?:("(?:[^"\\]|\\.)*")|(\'(?:[^\'\\]|\\.)*\')|(-?\d+(?:\.\d+)?)|([A-Za-z_$][\w$]*)|(=>|\.\.\.|[{}()\[\]<>:;,|&?=]))')


def tokenize(s):
    pos, out = 0, []
    while pos < len(s):
        m = TOK.match(s, pos)
        if not m:
            if s[pos:].strip() == "":
                break
            pos += 1
            continue
        pos = m.end()
        if m.group(1) is not None: out.append(("str", json.loads(m.group(1))))
        elif m.group(2) is not None: out.append(("str", m.group(2)[1:-1]))
        elif m.group(3) is not None: out.append(("num", float(m.group(3))))
        elif m.group(4) is not None: out.append(("id", m.group(4)))
        else: out.append(("p", m.group(5)))
    return out


class P:
    def __init__(self, toks): self.t, self.i = toks, 0
    def peek(self, k=0): return self.t[self.i + k] if self.i + k < len(self.t) else (None, None)
    def eat(self, v=None):
        tok = self.peek()
        if v is not None and tok[1] != v: raise SyntaxError(f"expected {v} got {tok} at {self.i}")
        self.i += 1
        return tok
    def is_p(self, v): return self.peek() == ("p", v)

    def union(self):
        if self.is_p("|"): self.eat()
        parts = [self.inter()]
        while self.is_p("|"):
            self.eat(); parts.append(self.inter())
        return parts[0] if len(parts) == 1 else ("union", parts)

    def inter(self):
        parts = [self.postfix()]
        while self.is_p("&"):
            self.eat(); parts.append(self.postfix())
        return parts[0] if len(parts) == 1 else ("inter", parts)

    def postfix(self):
        n = self.primary()
        while self.is_p("["):
            if self.peek(1) == ("p", "]"):
                self.eat(); self.eat(); n = ("arr", n)
            elif self.peek(1)[0] == "str":
                self.eat(); key = self.eat()[1]; self.eat("]"); n = ("index", n, key)
            else:
                break
        return n

    def primary(self):
        k, v = self.peek()
        if k == "str": self.eat(); return ("lit", v)
        if k == "num": self.eat(); return ("lit", v)
        if (k, v) == ("p", "("):
            self.eat(); n = self.union(); self.eat(")"); return n
        if (k, v) == ("p", "{"): return self.obj()
        if (k, v) == ("p", "["):
            self.eat(); items = []
            while not self.is_p("]"):
                items.append(self.union())
                if self.is_p(","): self.eat()
            self.eat("]"); return ("tuple", items)
        if k == "id":
            self.eat()
            if v in ("string", "number", "boolean", "null", "unknown", "undefined", "never", "any"): return ("prim", v)
            if v == "true": return ("lit", True)
            if v == "false": return ("lit", False)
            args = []
            if self.is_p("<"):
                self.eat()
                while not self.is_p(">"):
                    args.append(self.union())
                    if self.is_p(","): self.eat()
                self.eat(">")
            return ("ref", v, args)
        raise SyntaxError(f"bad token {k,v} at {self.i}")

    def obj(self):
        self.eat("{"); fields, index = {}, None
        while not self.is_p("}"):
            if self.is_p(";") or self.is_p(","): self.eat(); continue
            if self.is_p("["):  # index signature [k: string]: T
                self.eat(); self.eat(); self.eat(":"); self.eat(); self.eat("]"); self.eat(":"); index = self.union(); continue
            k, name = self.eat()
            if k == "id" and name == "readonly": k, name = self.eat()
            opt = False
            if self.is_p("?"): self.eat(); opt = True
            self.eat(":")
            fields[name] = (opt, self.union())
        self.eat("}")
        return ("obj", fields, index)


def parse_file(path):
    s = strip_comments((FE / path).read_text())
    if "console-credits" in path: s = re.sub(r"\bWalletBucket\b", "ConsoleWalletBucket", s)
    out = {}
    for m in re.finditer(r"(?m)^export type (\w+)(?:<([^>]*)>)? =", s):
        start = m.end()
        # find end: next `;` at depth 0
        depth, j = 0, start
        while j < len(s):
            c = s[j]
            if c in "{[(<": depth += 1
            elif c in "}])": depth -= 1
            elif c == ">" and s[j - 1] != "=": depth -= 1
            elif c == ";" and depth <= 0: break
            j += 1
        body = s[start:j]
        try:
            out[m.group(1)] = ([x.strip() for x in (m.group(2) or "").split(",") if x.strip()], P(tokenize(body)).union())
        except Exception as e:
            out[m.group(1)] = ([], ("unparsed", str(e)))
    return out


ENV = {}
for f in FILES:
    ENV.update(parse_file(f))


def resolve(node, subst):
    if node[0] == "ref" and node[1] in subst: return subst[node[1]]
    return node


class Checker:
    def __init__(self): self.errors, self.extra = [], set()

    def check(self, v, node, path, subst=None, report=True):
        subst = subst or {}
        errs = []
        self._check(v, node, path, subst, errs)
        return errs

    def _check(self, v, node, path, subst, errs):
        node = resolve(node, subst)
        t = node[0]
        if t == "prim":
            p = node[1]
            ok = {"string": isinstance(v, str), "number": isinstance(v, (int, float)) and not isinstance(v, bool), "boolean": isinstance(v, bool),
                  "null": v is None, "unknown": True, "any": True, "undefined": v is None, "never": False}[p]
            if not ok: errs.append(f"{path}: expected {p}, got {kind(v)}")
        elif t == "lit":
            if v != node[1] or isinstance(v, bool) != isinstance(node[1], bool): errs.append(f"{path}: expected literal {node[1]!r}, got {v!r}")
        elif t == "arr":
            if not isinstance(v, list): errs.append(f"{path}: expected array, got {kind(v)}"); return
            for i, x in enumerate(v): self._check(x, node[1], f"{path}[{i}]", subst, errs)
        elif t == "tuple":
            if not isinstance(v, list) or len(v) != len(node[1]): errs.append(f"{path}: expected tuple of {len(node[1])}, got {v!r:.60}"); return
            for i, (x, n) in enumerate(zip(v, node[1])): self._check(x, n, f"{path}[{i}]", subst, errs)
        elif t == "union":
            best = None
            for m in node[1]:
                e = []
                self._check(v, m, path, subst, e)
                if not e: return
                if best is None or len(e) < len(best): best = e
            lits = [m[1] for m in node[1] if m[0] == "lit"]
            if lits and all(isinstance(m, tuple) and m[0] in ("lit", "prim") for m in node[1]) and not isinstance(v, (dict, list)):
                errs.append(f"{path}: value {v!r} not in {lits!r} (+{[m[1] for m in node[1] if m[0]=='prim']})")
            else:
                errs.extend(best or [f"{path}: no union member matches"])
        elif t == "inter":
            for m in node[1]: self._check(v, m, path, subst, errs)
        elif t == "obj":
            if not isinstance(v, dict): errs.append(f"{path}: expected object, got {kind(v)}"); return
            for k, (opt, n) in node[1].items():
                if k not in v:
                    if not opt: errs.append(f"{path}.{k}: required by TS but absent from response")
                else:
                    self._check(v[k], n, f"{path}.{k}", subst, errs)
            if node[2] is not None:
                for k, x in v.items():
                    if k not in node[1]: self._check(x, node[2], f"{path}.{k}", subst, errs)
        elif t == "ref":
            name, args = node[1], node[2]
            if name == "Record":
                if not isinstance(v, dict): errs.append(f"{path}: expected object (Record), got {kind(v)}"); return
                for k, x in v.items(): self._check(x, args[1], f"{path}[{k!r}]", subst, errs)
            elif name in ("Partial", "Required"):
                inner = self.expand(args[0], subst)
                self._check(v, partial(inner), path, subst, errs)
            elif name in ("Omit", "Pick"):
                inner = self.expand(args[0], subst)
                keys = keyset(args[1])
                if inner[0] == "obj":
                    f = {k: x for k, x in inner[1].items() if (k not in keys if name == "Omit" else k in keys)}
                    self._check(v, ("obj", f, inner[2]), path, subst, errs)
            elif name in ENV:
                params, body = ENV[name]
                if body[0] == "unparsed": errs.append(f"{path}: TS type {name} could not be parsed: {body[1]}"); return
                new = dict(zip(params, [resolve(a, subst) for a in args])) if params else {}
                self._check(v, body, path, new, errs)
            else:
                errs.append(f"{path}: unknown TS type {name}")
        elif t == "index":
            base = self.expand(node[1], subst)
            if base[0] == "obj" and node[2] in base[1]: self._check(v, base[1][node[2]][1], path, subst, errs)
            else: errs.append(f"{path}: cannot resolve index {node[2]}")
        elif t == "unparsed":
            errs.append(f"{path}: unparsed {node[1]}")

    def expand(self, node, subst):
        node = resolve(node, subst)
        if node[0] == "ref" and node[1] in ENV:
            params, body = ENV[node[1]]
            return self.expand(body, dict(zip(params, node[2])))
        if node[0] == "inter":
            fields = {}
            for m in node[1]:
                e = self.expand(m, subst)
                if e[0] == "obj": fields.update(e[1])
            return ("obj", fields, None)
        return node


def partial(node):
    if node[0] == "obj": return ("obj", {k: (True, n) for k, (o, n) in node[1].items()}, node[2])
    return node


def keyset(node):
    if node[0] == "lit": return {node[1]}
    if node[0] == "union": return {m[1] for m in node[1] if m[0] == "lit"}
    return set()


def kind(v):
    return "null" if v is None else type(v).__name__


def extras(v, node, subst=None, path="$"):
    """Keys present in the live value that the TS type does not declare (info only)."""
    out = []
    ck = Checker()
    subst = subst or {}
    node = ck.expand(node, subst) if node[0] in ("ref", "inter") else node
    if node[0] == "obj" and isinstance(v, dict):
        for k, x in v.items():
            if k not in node[1]:
                if node[2] is None: out.append(f"{path}.{k}")
            else:
                out += extras(x, node[1][k][1], subst, f"{path}.{k}")
    elif node[0] == "arr" and isinstance(v, list) and v:
        out += extras(v[0], node[1], subst, path + "[]")
    elif node[0] == "union":
        pass
    return out


def run(value, typename, args=None):
    node = ("ref", typename, args or [])
    ck = Checker()
    errs = ck.check(value, node, "$")
    return errs


def main(path, typename):
    d = json.load(open(path))
    v = d["response"] if isinstance(d, dict) and "response" in d else d
    for e in run(v, typename): print("  MISMATCH", e)
    print("  ok" if not run(v, typename) else "")


if __name__ == "__main__":
    import sys
    main(sys.argv[1], sys.argv[2])
