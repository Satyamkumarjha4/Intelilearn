#!/bin/bash
# docker compose wrapper for the X2 stack: ONLY project socra-x2 (never socra-audit). Ports: frontend 7400 (host next start), backend 7410, fake LLM 7420.
cd "/home/satyamkumarjha/WebDev/Lesson Crafter"
export AUDIT_PERSONA_PASSWORD=$(sed -n 's/^AUDIT_PERSONA_PASSWORD=//p' docs/audit/2026-11-21/personas.local)
export FRONTEND_PORT=7400 BACKEND_PORT=7410 AUDIT_FRONTEND_PORT=7400 AUDIT_BACKEND_PORT=7410 AUDIT_FAKE_LLM_PORT=7420
exec docker compose -p socra-x2 -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml -f docs/audit/2026-11-21/X2/scripts/x2-override.yml --profile e2e "$@"
