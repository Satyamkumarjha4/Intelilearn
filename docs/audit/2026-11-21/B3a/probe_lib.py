"""B3a probe helpers: talk to the local audit stack only (127.0.0.1), never print secrets.

FRONT = the Next proxy (what a browser reaches), BACK = Django directly (the published audit port).
The persona password is read from personas.local into memory and never printed.
"""

import os
import pathlib
import re

import httpx

FRONT = "http://127.0.0.1:7200"
BACK = "http://127.0.0.1:7210"
RUN = pathlib.Path(__file__).resolve().parent.parent
_PW = None


def persona_password() -> str:
    global _PW
    if _PW is None:
        text = (RUN / "personas.local").read_text()
        _PW = re.search(r"^AUDIT_PERSONA_PASSWORD=(.+)$", text, re.M).group(1).strip()
    return _PW


def persona(slug: str) -> str:
    return f"audit-{slug}@example.test"


class Browser:
    """One cookie jar, the CSRF dance done, optional fixed X-Forwarded-For."""

    def __init__(self, base: str = FRONT, xff: str | None = None):
        self.base = base
        self.http = httpx.Client(base_url=base, timeout=30, follow_redirects=False)
        self.xff = xff
        self.http.get("/api/auth/csrf")

    @property
    def csrf(self) -> str:
        return self.http.cookies.get("csrftoken", "")

    def headers(self, extra=None, xff=None):
        h = {"X-CSRFToken": self.csrf}
        if xff or self.xff:
            h["X-Forwarded-For"] = xff or self.xff
        if extra:
            h.update(extra)
        return h

    def post(self, path, json=None, xff=None, headers=None, csrf=True):
        h = self.headers(headers, xff) if csrf else ({"X-Forwarded-For": xff} if xff else {})
        return self.http.post(path, json=json, headers=h)

    def get(self, path, xff=None, **kw):
        h = {"X-Forwarded-For": xff or self.xff} if (xff or self.xff) else {}
        return self.http.get(path, headers=h, **kw)


def outbox_code(email: str, kind: str | None = None, after: int = 0, wait_s: float = 20) -> str | None:
    """The newest 6-digit code mailed to `email` (audit stack outbox; DEBUG-only endpoint). The worker delivers mail
    asynchronously, so this polls until the outbox holds more than `after` code mails of that kind."""
    import time

    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        r = httpx.get(f"{BACK}/api/dev/outbox", params={"email": email}, timeout=10)
        rows = [m for m in r.json().get("messages", []) if (not kind or m["kind"] == kind) and m["text"]]
        if len(rows) > after:
            found = re.search(r"code is (\d{6})", rows[0]["text"])
            if found:
                return found.group(1)
        time.sleep(0.5)
    return None


def outbox_count(email: str, kind: str | None = None) -> int:
    r = httpx.get(f"{BACK}/api/dev/outbox", params={"email": email}, timeout=10)
    return len([m for m in r.json().get("messages", []) if (not kind or m["kind"] == kind) and m["text"]])


def cookie_flags(response: httpx.Response) -> list[str]:
    """Set-Cookie headers with the VALUE replaced, so nothing secret is printed."""
    out = []
    for raw in response.headers.get_list("set-cookie"):
        name, _, rest = raw.partition("=")
        _, _, attrs = rest.partition(";")
        out.append(f"{name}=<redacted>;{attrs}")
    return out


if __name__ == "__main__":
    print(os.path.basename(__file__), "ok")
