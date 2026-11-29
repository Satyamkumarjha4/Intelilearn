"""B3c probe helpers: the local audit stack only (Django on 127.0.0.1:7210). Never prints a secret.

The persona password is read from personas.local into memory. The fake gateway's signing secret is the compose
default `audit-fake-gateway-secret` (public in docker-compose.audit.yml; no AUDIT_FAKE_GATEWAY_SECRET in .env), which
is itself a finding (B3c-00x): it is used here only against this throwaway stack.
"""

import hashlib
import hmac
import json
import pathlib
import re
import uuid
from datetime import UTC, datetime

import httpx

BACK = "http://127.0.0.1:7210"
RUN = pathlib.Path(__file__).resolve().parent.parent
FAKE_SECRET = "audit-fake-gateway-secret"  # the repo's compose default, not a real secret


def password() -> str:
    text = (RUN / "personas.local").read_text()
    return re.search(r"^AUDIT_PERSONA_PASSWORD=(.+)$", text, re.M).group(1).strip()


class Session:
    def __init__(self, slug: str | None = None):
        self.http = httpx.Client(base_url=BACK, timeout=60)
        self.http.get("/api/auth/csrf")
        if slug:
            r = self.post("/api/auth/login", {"email": f"audit-{slug}@example.test", "password": password()})
            assert r.status_code == 200, (slug, r.status_code, r.text[:200])

    def h(self, extra=None):
        h = {"X-CSRFToken": self.http.cookies.get("csrftoken", "")}
        h.update(extra or {})
        return h

    def post(self, path, body=None, headers=None):
        return self.http.post(path, json=body, headers=self.h(headers))

    def patch(self, path, body=None):
        return self.http.patch(path, json=body, headers=self.h())

    def get(self, path, **kw):
        return self.http.get(path, **kw)

    def balance(self) -> int:
        return self.get("/api/credits/balance").json()["balance"]


def sign(body: bytes, secret: str = FAKE_SECRET) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def fake_event(kind, order, amount=None, event_id=None, payment_ref=None, currency="INR") -> bytes:
    return json.dumps({
        "id": event_id or f"evt_{uuid.uuid4().hex}", "type": kind, "provider_ref": f"fake_{order['id']}",
        "amount_paise": order["amount_paise"] if amount is None else amount, "currency": currency,
        "occurred_at": datetime.now(UTC).isoformat(), "payment_ref": payment_ref or f"pay_{order['id']}",
    }).encode()


def webhook(body: bytes, signature: str | None = None, gateway="fake"):
    sig = sign(body) if signature is None else signature
    return httpx.post(f"{BACK}/api/payments/webhooks/{gateway}", content=body,
                      headers={"X-Fake-Signature": sig, "Content-Type": "application/json"}, timeout=60)
