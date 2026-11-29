import pathlib, subprocess, sys, shutil, json
APP = pathlib.Path("/app")
M = [
 ("M01 sixth try allowed (attempts lte)", "accounts/verification/checker.py", 'attempts__lt=F("max_attempts")', 'attempts__lte=F("max_attempts")'),
 ("M02 code valid at its expiry instant", "accounts/verification/checker.py", "expires_at__gt=now,", "expires_at__gte=now,"),
 ("M03 lock needs a 4th strike", "accounts/verification/locks.py", "if lock.strikes >= config.lock_strikes:", "if lock.strikes > config.lock_strikes:"),
 ("M04 lock lasts to its expiry instant", "accounts/verification/locks.py", "return until is not None and until > self.clock.now()", "return until is not None and until >= self.clock.now()"),
 ("M05 strike window doubled", "accounts/verification/locks.py", "if lock.updated_at < now - config.lock_window:", "if lock.updated_at < now - config.lock_window - config.lock_window:"),
 ("M06 signup ticket not matched to the row", "accounts/verification/signup.py", "rows.filter(pk=pending_id, email_canonical=canonical,", "rows.filter(email_canonical=canonical,"),
 ("M07 legacy counts as proved", "accounts/identity/linking.py", "proved = by_email.email_proved_by_owner", "proved = by_email.is_email_verified"),
 ("M08 staff may be linked", "accounts/identity/linking.py", "if user.is_staff or user.is_superuser:", "if False:"),
 ("M09 closed account may sign in", "accounts/identity/linking.py", "if not user.is_active or user.deleted_at is not None:", "if False:"),
 ("M10 other-identity refusal off", "accounts/identity/linking.py", "if email_owner_has_other_identity:", "if False:"),
 ("M11 unverified provider email accepted", "accounts/identity/linking.py", "if not identity.email_verified:", "if False:"),
 ("M12 tz change allowed at the lock end instant", "accounts/timezones.py", "return until if until > self.now() else None", "return until if until >= self.now() else None"),
 ("M13 tz lock is 29 days", "accounts/timezones.py", "LOCK = timedelta(days=30)", "LOCK = timedelta(days=29)"),
 ("M14 legacy in PROVED_BY_OWNER", "accounts/models.py", 'PROVED_BY_OWNER = frozenset({"code", "google", "microsoft"})', 'PROVED_BY_OWNER = frozenset({"code", "google", "microsoft", "legacy"})'),
 ("M15 accept_terms not required (register)", "accounts/serializers.py", "if value is not True:\n            raise serializers.ValidationError(CONSENT_MESSAGE)", "if False:\n            raise serializers.ValidationError(CONSENT_MESSAGE)"),
 ("M16 revoke_all revokes nothing", "accounts/tokens.py", "rows = [BlacklistedToken(token=token) for token in live]", "rows = []"),
 ("M17 reset does not revoke sessions", "accounts/verification/reset.py", "            RefreshTokens.revoke_all(user)\n", "            pass\n"),
 ("M18 take-over does not revoke sessions", "accounts/verification/activation.py", "        RefreshTokens.revoke_all(user)\n", "        pass\n"),
 ("M19 id-token nonce not checked", "accounts/identity/tokens.py", 'raise InvalidIdToken("wrong nonce")', "pass"),
 ("M20 new code does not cancel the old", "accounts/verification/issuer.py", ").update(invalidated_at=now)", ").update(invalidated_at=None)"),
 ("M21 csrf not enforced on auth endpoints", "accounts/views.py", "CookieJWTAuthentication().enforce_csrf(request)", "pass"),
 ("M22 cookies not httpOnly", "accounts/cookies.py", "httponly=True,", "httponly=False,"),
 ("M23 oauth state not compared", "accounts/identity/state.py", "if not secrets.compare_digest(ticket.state.encode(), returned_state.encode()):", "if False:"),
 ("M24 plus-tag kept for non-gmail", "accounts/emailrules/canonical.py", 'local = local.split("+", 1)[0]', 'local = local.split("+", 1)[0] if domain in cls.GMAIL_DOMAINS else local'),
 ("M25 reset skips password rules", "accounts/views.py", "PasswordReset.check_password(new_password, email)", "pass"),
 ("M26 finish does not need terms", "accounts/identity/signin.py", "if accept_terms is not True:", "if False:"),
 ("M27 google 'True' string accepted", "accounts/identity/google.py", 'verified == "true"', 'str(verified).lower() == "true"'),
 ("M28 purge keeps expired pending", "accounts/purge.py", "PendingSignup.objects.filter(expires_at__lt=now)", "PendingSignup.objects.filter(expires_at__gt=now)"),
 ("M29 oauth next not sanitised", "accounts/identity/state.py", "next=RedirectPolicy.safe_next(next_value),", "next=str(next_value or '/lessons'),"),
 ("M30 verify needs no signup ticket", "accounts/verification/signup.py", "if pending_id is None or canonical is None:\n            return None  # no try", "if canonical is None:\n            return None  # no try"),
 ("M31 weak-password spends no try (order swapped: check limits first)", "accounts/views.py", "        try:\n            PasswordReset.check_password(new_password, email)\n        except WeakPassword as weak:\n            raise ValidationError({\"new_password\": weak.messages}) from weak\n        CodeLimits().enforce(request, self, email, CodeLimits.CHECK)\n", "        CodeLimits().enforce(request, self, email, CodeLimits.CHECK)\n        try:\n            PasswordReset.check_password(new_password, email)\n        except WeakPassword as weak:\n            raise ValidationError({\"new_password\": weak.messages}) from weak\n"),
 ("M32 account_ready sent twice", "accounts/verification/activation.py", "for receiver, outcome in account_ready.send_robust(sender=User, user=user):", "for receiver, outcome in list(account_ready.send_robust(sender=User, user=user)) + list(account_ready.send_robust(sender=User, user=user)):"),
 ("M33 refused staff linked on subject path (REFUSE_STAFF only after)", "accounts/identity/linking.py", "return self._for_account(\n                by_subject.user, LinkDecision.SIGN_IN\n            )", "return LinkDecision.SIGN_IN"),
 ("M34 signed-up timezone ignored", "accounts/verification/activation.py", "        if TimeZoneNames.is_valid(pending.timezone):  # a name no zone database knows must not stop anyone signing up\n            ProfileTimezone().apply(user.profile, pending.timezone)", "        if False:\n            ProfileTimezone().apply(user.profile, pending.timezone)"),
 ("M35 erasure leaves email locks", "credits/erasure.py", "        self.locks().delete()\n", "        pass\n"),
 ("M36 erasure leaves identities", "credits/erasure.py", "        self.identities().delete()\n", "        pass\n"),
 ("M37 erasure leaves mail log", "credits/erasure.py", "        self.mail().delete()\n", "        pass\n"),
 ("M38 erasure leaves pending sign-up", "credits/erasure.py", "        self.pending().delete()\n", "        pass\n"),
]

VIEWS = ["/tests/accounts/test_views.py", "/tests/accounts/test_views_verify.py", "/tests/accounts/test_views_reset.py", "/tests/accounts/test_views_oauth.py", "/tests/accounts/test_views_profile.py"]
TZ = ["/tests/accounts/test_timezones.py", "/tests/accounts/test_views_timezone.py", "/tests/accounts/test_views_profile.py"]
IDENT = ["/tests/accounts/identity"]
VERIF = ["/tests/accounts/verification"]
def tests_for(name, rel):
    n = name[:3]
    if n in ("M10","M11","M33"): return IDENT + ["/tests/accounts/test_views_oauth.py"]
    if n in ("M12","M13"): return TZ
    if n == "M14": return IDENT + ["/tests/accounts/test_models.py", "/tests/accounts/test_user_verification.py", "/tests/accounts/test_views_oauth.py"]
    if n == "M15": return ["/tests/accounts/test_views.py", "/tests/accounts/test_views_verify.py", "/tests/accounts/test_views_oauth.py"]
    if n in ("M16","M17","M18"): return ["/tests/accounts/test_views_reset.py", "/tests/accounts/test_views_oauth.py", "/tests/accounts/test_tokens_and_links.py"]
    if n in ("M19","M27"): return ["/tests/accounts/identity/test_tokens.py", "/tests/accounts/identity/test_google_provider.py"]
    if n == "M20": return VERIF + ["/tests/accounts/test_views_verify.py"]
    if n == "M21": return VIEWS
    if n == "M22": return ["/tests/accounts/test_cookies.py", "/tests/accounts/test_views.py"]
    if n in ("M23","M26","M29"): return ["/tests/accounts/test_views_oauth.py", "/tests/accounts/identity"]
    if n == "M24": return ["/tests/accounts/emailrules", "/tests/accounts/test_views_verify.py"]
    if n in ("M25","M31"): return ["/tests/accounts/test_views_reset.py"]
    if n == "M28": return ["/tests/accounts/test_purge.py"]
    if n == "M30": return ["/tests/accounts/test_views_verify.py", "/tests/accounts/verification"]
    if n == "M32": return VERIF + ["/tests/accounts/test_views_verify.py"]
    if n == "M34": return ["/tests/accounts/test_views_verify.py", "/tests/accounts/test_views.py"] + TZ
    if n in ("M35","M36","M37","M38"): return ["/tests/credits/test_account_erasure.py", "/tests/credits/test_account_erasure_traces.py", "/tests/console/test_learner_erasure.py"]
    return ["/tests/accounts"]

only = sys.argv[1:]
DONE = ("M01","M02","M03","M04","M05","M06","M07","M08","M09")
out = []
for name, rel, old, new in M:
    if only and not any(name.startswith(o) for o in only):
        continue
    if not only and name[:3] in DONE:
        continue
    path = APP / rel
    src = path.read_text()
    if src.count(old) != 1:
        out.append((name, "SKIP: pattern count %d" % src.count(old), "")); print(out[-1], flush=True); continue
    path.write_text(src.replace(old, new))
    try:
        tests = [t for t in tests_for(name, rel) if pathlib.Path(t).exists()]
        r = subprocess.run(["pytest", "-c", "pyproject.toml", *tests, "-x", "-q", "-n", "0", "--reuse-db", "-p", "no:cacheprovider",
                            "--ignore=/tests/accounts/test_b2d_proofs.py"], capture_output=True, text=True, cwd="/app")
        tail = r.stdout.strip().splitlines()
        first = next((l for l in tail if l.startswith("FAILED") or l.startswith("ERROR")), "")
        status = "CAUGHT" if r.returncode != 0 else "SURVIVED"
        out.append((name, status, first[:160]))
    finally:
        path.write_text(src)
    print(out[-1], flush=True)
