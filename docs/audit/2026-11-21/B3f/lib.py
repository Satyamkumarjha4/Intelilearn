"""B3f probe helpers. Local audit stack only (mock mode). The persona password is read from the git-ignored
`personas.local` into memory and never printed. Run with `backend/.venv/bin/python` (it has httpx)."""

import os
import pathlib
import re
import subprocess

import httpx

BACK = os.environ.get("AUDIT_API", "http://127.0.0.1:7210")
RUN = pathlib.Path(__file__).resolve().parent.parent
ROOT = RUN.parent.parent.parent
ZERO = "00000000-0000-0000-0000-000000000000"
_PW = None


def persona_password() -> str:
    global _PW
    if _PW is None:
        _PW = re.search(r"^AUDIT_PERSONA_PASSWORD=(.+)$", (RUN / "personas.local").read_text(), re.M).group(1).strip()
    return _PW


class Session:
    """A cookie-jar client: `Session()` is anonymous; `Session.login(email)` signs in with the CSRF header done."""

    def __init__(self, base=BACK):
        if not base.startswith(("http://127.0.0.1", "http://localhost")):
            raise SystemExit("B3f probes only talk to the local audit stack")
        self.http = httpx.Client(base_url=base, timeout=120, follow_redirects=False)

    @classmethod
    def login(cls, email: str, password: str | None = None) -> "Session":
        s = cls()
        s.http.get("/api/auth/csrf")
        r = s.post("/api/auth/login", {"email": email, "password": password or persona_password()})
        if r.status_code != 200:
            raise SystemExit(f"login {email}: {r.status_code} {r.text[:120]}")
        return s

    @classmethod
    def persona(cls, slug: str) -> "Session":
        return cls.login(f"audit-{slug}@example.test")

    def csrf(self):
        return {"X-CSRFToken": self.http.cookies.get("csrftoken", "")}

    def request(self, method, path, body=None, csrf=True, headers=None, **kw):
        h = {**(self.csrf() if csrf else {}), **(headers or {})}
        if body is not None:
            kw["json"] = body
        return self.http.request(method, path, headers=h, **kw)

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.request("POST", path, body if body is not None else {}, **kw)

    def patch(self, path, body, **kw):
        return self.request("PATCH", path, body, **kw)

    def put(self, path, body, **kw):
        return self.request("PUT", path, body, **kw)

    def delete(self, path, body=None, **kw):
        return self.request("DELETE", path, body, **kw)


COMPOSE = (
    "FRONTEND_PORT=7200 BACKEND_PORT=7210 AUDIT_FRONTEND_PORT=7200 AUDIT_BACKEND_PORT=7210 AUDIT_FAKE_LLM_PORT=7220 "
    "docker compose -p socra-audit -f docker-compose.yml -f docker-compose.audit.yml "
    "-f docker-compose.audit-mock.yml --profile e2e"
)


def sh(cmd: str, stdin: str | None = None) -> str:
    """Run a command in the repo root (docker compose of the audit project only)."""
    out = subprocess.run(cmd, shell=True, cwd=ROOT, input=stdin, capture_output=True, text=True, timeout=300)
    return (out.stdout + out.stderr).strip()


def django(code: str) -> str:
    """Run a Python snippet inside the audit backend (manage.py shell); its stdout is returned."""
    return sh(f"{COMPOSE} exec -T backend python manage.py shell -v 0", stdin=code)


def sql(query: str) -> str:
    return sh(f"{COMPOSE} exec -T db sh -c 'psql -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" -At'", stdin=query)
