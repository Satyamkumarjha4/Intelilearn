#!/bin/bash
cd "/home/satyamkumarjha/WebDev/Lesson Crafter"
export AUDIT_PERSONA_PASSWORD=$(sed -n 's/^AUDIT_PERSONA_PASSWORD=//p' docs/audit/2026-11-21/personas.local)
export FRONTEND_PORT=7300 BACKEND_PORT=7310 AUDIT_FRONTEND_PORT=7300 AUDIT_BACKEND_PORT=7310 AUDIT_FAKE_LLM_PORT=7320
exec docker compose -p socra-x1 -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml -f /tmp/claude-1000/-home-satyamkumarjha-WebDev-Lesson-Crafter/0973348b-e72a-4b6d-8455-32212d5fc98f/scratchpad/x1-override.yml --profile e2e "$@"
