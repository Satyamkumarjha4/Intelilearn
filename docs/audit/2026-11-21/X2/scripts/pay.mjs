// Signed fake-gateway webhook sender (the provider's side of a payment), for the X2 stack only.
import { execFileSync } from "node:child_process";
import { createHmac } from "node:crypto";
import { BASE } from "./lib.mjs";
let secret = null;
function fakeSecret() {
  if (!secret) secret = execFileSync("bash", ["/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/scripts/x2c.sh", "exec", "-T", "backend", "sh", "-c", "printf %s \"$PAYMENT_FAKE_GATEWAY_SECRET\""], { encoding: "utf8" });
  return secret;
}
export async function webhook({ id, kind = "succeeded", orderId, amount_paise, payment_ref }) {
  const body = JSON.stringify({ id: id ?? `x2-${Date.now()}-${Math.random().toString(36).slice(2)}`, type: kind, provider_ref: `fake_${orderId}`, payment_ref: payment_ref ?? `pay_${orderId.slice(0, 8)}`, amount_paise, currency: "INR", occurred_at: new Date().toISOString() });
  const sig = createHmac("sha256", fakeSecret()).update(body).digest("hex");
  const r = await fetch(`${BASE}/api/payments/webhooks/fake`, { method: "POST", body, headers: { "Content-Type": "application/json", "X-Fake-Signature": sig } });
  return { status: r.status, text: (await r.text()).slice(0, 200), body };
}
