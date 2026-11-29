import { RouteGuard } from "../../../../frontend/lib/route-guard";
import { RedirectPolicy } from "../../../../frontend/lib/safe-redirect";
const t = RouteGuard.redirectFor("/auth", "?next=" + encodeURIComponent("/.//evil.example"), { signedIn: true, onboarded: true });
console.log("RouteGuard target:", t);
console.log("proxy.ts redirect URL:", new URL(t!, "http://localhost:3000/auth?next=x").href);
console.log("safeNext:", RedirectPolicy.safeNext("/.//evil.example"));
