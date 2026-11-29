"""Probe helper for X1. Usage: python3 p.py PERSONA METHOD PATH [JSON_BODY] [-H 'K: V']... [--save NAME] [--nocsrf] [--anon]

Keeps one cookie jar per persona (scratchpad/jars/). Never prints cookies or the password. Saves a trimmed, redacted
record to docs/audit/2026-11-21/X1/probes/NAME.json when --save is given.
"""
import json, os, pathlib, re, sys
import requests

BASE = os.environ.get("X1_BASE", "http://localhost:7310")
RUN = pathlib.Path("/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21")
SCR = pathlib.Path("/tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad")
JARS = SCR / "jars"
JARS.mkdir(exist_ok=True)
PROBES = RUN / "X1" / "probes"
PROBES.mkdir(parents=True, exist_ok=True)


def password():
    for line in (RUN / "personas.local").read_text().splitlines():
        if line.startswith("AUDIT_PERSONA_PASSWORD="):
            return line.split("=", 1)[1]


def session(persona):
    s = requests.Session()
    jar = JARS / f"{persona}.json"
    if jar.exists():
        s.cookies.update(json.loads(jar.read_text()))
    return s, jar


def save_jar(s, jar):
    jar.write_text(json.dumps(requests.utils.dict_from_cookiejar(s.cookies)))
    os.chmod(jar, 0o600)


def csrf(s):
    if "csrftoken" not in s.cookies:
        s.get(BASE + "/api/auth/csrf")
    return s.cookies.get("csrftoken", "")


def login(persona):
    s, jar = session(persona)
    token = csrf(s)
    r = s.post(BASE + "/api/auth/login", json={"email": f"audit-{persona}@example.test", "password": password()},
               headers={"X-CSRFToken": token, "X-Forwarded-For": f"10.9.{abs(hash(persona)) % 200}.1"})
    save_jar(s, jar)
    return r


def redact(text):
    return re.sub(r"(lc_(?:access|refresh|session|signup|oauth|finish)|csrftoken|sessionid)=[^;,\s]+", r"\1=<redacted>", text)


def call(persona, method, path, body=None, headers=None, save=None, nocsrf=False, anon=False, xff=None, quiet=False):
    s, jar = (requests.Session(), None) if anon else session(persona)
    h = dict(headers or {})
    if xff:
        h["X-Forwarded-For"] = xff
    if method.upper() in ("POST", "PUT", "PATCH", "DELETE") and not nocsrf and not anon:
        h["X-CSRFToken"] = csrf(s)
    kw = {}
    if body is not None:
        kw["json"] = body
    r = s.request(method.upper(), BASE + path, headers=h, allow_redirects=False, timeout=130, **kw)
    if jar:
        save_jar(s, jar)
    try:
        data = r.json()
    except Exception:
        data = r.text[:600]
    keep = {k: v for k, v in r.headers.items() if k.lower() in ("content-type", "retry-after", "allow", "location", "www-authenticate", "vary", "cache-control")}
    cookies = sorted({c.split("=")[0] for c in r.headers.get("Set-Cookie", "").replace(", ", "\n").split("\n") if "=" in c})
    rec = {"request": f"{method.upper()} {path}", "persona": "anon" if anon else persona, "body_sent": body, "status": r.status_code,
           "headers": keep, "set_cookie_names": cookies, "response": data}
    if save:
        txt = redact(json.dumps(rec, indent=1, default=str))
        if len(txt) > 30000:
            txt = txt[:30000] + "\n... truncated"
        (PROBES / f"{save}.json").write_text(txt)
    if not quiet:
        out = json.dumps(data, default=str)
        print(r.status_code, keep.get("Retry-After", ""), out[:int(os.environ.get("X1_MAX", "1500"))])
    return r


if __name__ == "__main__":
    a = sys.argv[1:]
    persona, method, path = a[0], a[1], a[2]
    rest = a[3:]
    body = None
    headers = {}
    save = None
    nocsrf = anon = False
    i = 0
    while i < len(rest):
        x = rest[i]
        if x == "-H":
            k, v = rest[i + 1].split(": ", 1)
            headers[k] = v
            i += 2
        elif x == "--save":
            save = rest[i + 1]
            i += 2
        elif x == "--nocsrf":
            nocsrf = True
            i += 1
        elif x == "--anon":
            anon = True
            i += 1
        elif x == "login":
            i += 1
        else:
            body = json.loads(x)
            i += 1
    if method.upper() == "LOGIN":
        r = login(persona)
        print(r.status_code, json.dumps(r.json())[:300])
    else:
        call(persona, method, path, body, headers, save, nocsrf, anon)
