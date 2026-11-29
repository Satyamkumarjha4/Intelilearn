"""Tiny API client for the audit stack (host side). Reads the persona password from personas.local; never prints it."""
import json, os, pathlib, time, uuid
import httpx

BASE = os.environ.get("L1A_API", "http://localhost:7210/api")
PERSONAS = pathlib.Path(__file__).resolve().parents[1] / "personas.local"


def password() -> str:
    for line in PERSONAS.read_text().splitlines():
        if line.startswith("AUDIT_PERSONA_PASSWORD="):
            return line.split("=", 1)[1]
    raise SystemExit("no persona password")


class Api:
    def __init__(self, persona: str):
        self.c = httpx.Client(base_url=BASE, timeout=60, headers={"Origin": "http://localhost:7200", "Referer": "http://localhost:7200/"})
        self.c.get("/auth/csrf")
        r = self.post("/auth/login", {"email": f"audit-{persona}@example.test", "password": password()})
        if r.status_code != 200:
            raise SystemExit(f"login {persona}: {r.status_code} {r.text[:200]}")

    def _h(self, extra=None):
        h = {"X-CSRFToken": self.c.cookies.get("csrftoken") or ""}
        h.update(extra or {})
        return h

    def get(self, path, **kw):
        return self.c.get(path, headers=self._h(), **kw)

    def post(self, path, body=None, idem=False):
        return self.c.post(path, json=body or {}, headers=self._h({"Idempotency-Key": uuid.uuid4().hex} if idem else None))

    def patch(self, path, body):
        return self.c.patch(path, json=body, headers=self._h())

    def put(self, path, body):
        return self.c.put(path, json=body, headers=self._h())

    def wait_lesson(self, lesson_id, stages, timeout=600):
        t0 = time.time()
        while time.time() - t0 < timeout:
            body = self.get(f"/lessons/{lesson_id}").json()
            if body.get("stage") in stages:
                return body, time.time() - t0
            time.sleep(3)
        return body, time.time() - t0
