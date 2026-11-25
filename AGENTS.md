# Food Rescue backend instructions

- This repository owns only Django, PostgreSQL domain code, migrations, Admin, backend tests and backend documentation. The independent frontend is https://github.com/anhphu24/food-rescue-frontend.
- Read README.md, docs/BUSINESS_REQUIREMENTS.md and .ai-team/PROJECT_MEMORY.md before changing behavior. O-01 through O-11 are deferred, not approved rules.
- Use config.settings_greenfield and the guarded local PostgreSQL databases for development. Keep real credentials, data, SQLite checkpoints and generated files out of Git.
- Preserve server-side authentication, Membership authorization, integrity, transactions and coupon reuse protection. Coupon acquisition does not hold inventory. Do not restore order, reservation or pickup behavior.
- No REST API exists yet. Do not claim a connected frontend/backend flow until APIs and end-to-end tests exist.
- Run proportionate Django and PostgreSQL checks. Do not commit, push, deploy or change production data without explicit authorization.
