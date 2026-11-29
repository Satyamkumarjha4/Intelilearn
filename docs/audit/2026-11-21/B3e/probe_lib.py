"""B3e probe helpers. NOT RUN YET (the stack belongs to another stage). Talks to the local audit stack only.

BACK = Django directly (the published audit port, default 7210). The persona password is read from the git-ignored
`personas.local` into memory and never printed. Needs `httpx` (any Python with it; `backend/.venv` has it).
"""

import os
import pathlib
import re
import time

import httpx

BACK = os.environ.get("AUDIT_API", "http://127.0.0.1:7210")
RUN = pathlib.Path(__file__).resolve().parent.parent
_PW = None


def persona_password() -> str:
    global _PW
    if _PW is None:
        text = (RUN / "personas.local").read_text()
        _PW = re.search(r"^AUDIT_PERSONA_PASSWORD=(.+)$", text, re.M).group(1).strip()
    return _PW


class Learner:
    """A signed-in persona with its own cookie jar and the CSRF header done."""

    def __init__(self, slug: str = "new-learner"):
        if not BACK.startswith(("http://127.0.0.1", "http://localhost")):
            raise SystemExit("B3e probes only talk to the local audit stack")
        self.http = httpx.Client(base_url=BACK, timeout=300, follow_redirects=False)
        self.http.get("/api/auth/csrf")
        reply = self.post("/api/auth/login", {"email": f"audit-{slug}@example.test", "password": persona_password()})
        if reply.status_code != 200:
            raise SystemExit(f"login answered {reply.status_code}: {reply.text[:200]}")

    def headers(self, extra=None):
        return {"X-CSRFToken": self.http.cookies.get("csrftoken", ""), **(extra or {})}

    def post(self, path, body=None, headers=None):
        return self.http.post(path, json=body if body is not None else {}, headers=self.headers(headers))

    def put(self, path, body):
        return self.http.put(path, json=body, headers=self.headers())

    def get(self, path, **kw):
        return self.http.get(path, **kw)


def wait_for(read, done, what, timeout_s=180):
    deadline = time.monotonic() + timeout_s
    seen = None
    while time.monotonic() < deadline:
        seen = read()
        if done(seen):
            return seen
        time.sleep(1)
    raise SystemExit(f"{what} not ready after {timeout_s}s: {seen}")
