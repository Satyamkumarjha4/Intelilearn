"""P6 (in the audit backend container, no network): one signed Razorpay `payment.dispute.created` body for HALF the
payment, delivered twice under two different X-Razorpay-Event-Id headers (the header is not signed)."""
CODE = r'''
import hashlib, hmac, json, uuid
from accounts.models import User
from credits.ledger import Ledger
from credits.plans.desk import PurchaseDesk
from payments.config import GatewayConfig
from payments.events import OrderEvents
from payments.fulfilment import FulfilmentService
from payments.models import PaymentOrder
from payments.razorpay_gateway import RazorpayGateway
from django.utils import timezone
u = User.objects.get(email="audit-pro-plus@example.test")
start = Ledger().balance(u)
p = PurchaseDesk().open(u, "one_time", credits=100)
o = PaymentOrder.objects.create(user=u, purchase=p, gateway="razorpay", amount_paise=p.amount_paise, currency="INR",
    created_at=timezone.now(), status="paid", provider_ref="order_b3c_"+uuid.uuid4().hex[:8], payment_ref="pay_b3c_"+uuid.uuid4().hex[:8])
FulfilmentService().fulfil(o)
print("bought 100: balance", start, "->", Ledger().balance(u))
gw = RazorpayGateway(GatewayConfig({"webhook_secret": "b3c-test-only-not-a-secret", "key_id": "x", "key_secret": "y"}))
body = json.dumps({"event": "payment.dispute.created", "created_at": 1764000000, "payload": {"dispute": {"entity": {
    "id": "disp_b3c", "amount": o.amount_paise // 2, "currency": "INR", "payment_id": o.payment_ref}}}}).encode()
sig = hmac.new(b"b3c-test-only-not-a-secret", body, hashlib.sha256).hexdigest()
for header_id in ("evt_original", "evt_replayed_new_id"):
    events = gw.verify_webhook({"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": header_id}, body)
    a = [OrderEvents().apply("razorpay", e) for e in events]
    o.refresh_from_db()
    print(header_id, [x.outcome for x in a], "refunded_paise", o.refunded_paise, "of", o.amount_paise, "balance", Ledger().balance(u))
'''
import subprocess
out = subprocess.run(["docker", "compose", "-p", "socra-audit", "-f", "../../../../docker-compose.yml", "-f",
    "../../../../docker-compose.audit.yml", "-f", "../../../../docker-compose.audit-mock.yml", "exec", "-T", "backend",
    "python", "manage.py", "shell", "-c", CODE], capture_output=True, text=True)
print("\n".join(l for l in out.stdout.splitlines() if "objects imported" not in l)); print(out.stderr[-600:])
