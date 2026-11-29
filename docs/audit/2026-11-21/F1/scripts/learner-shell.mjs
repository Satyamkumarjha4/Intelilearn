// A Django shell in the audit stack's backend (synthetic accounts only), for seeding credits the screens cannot make.
import { execSync } from "node:child_process";

const REPO = "/home/satyamkumarjha/WebDev/Lesson Crafter";
const COMPOSE = "docker compose -p socra-audit -f docker-compose.yml -f docker-compose.audit.yml -f docker-compose.audit-mock.yml --profile e2e";

export function djangoShell(code) {
  execSync(`${COMPOSE} exec -T backend python manage.py shell`, { cwd: REPO, input: code, stdio: ["pipe", "pipe", "pipe"] });
}
