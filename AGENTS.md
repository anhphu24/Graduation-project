# Food Rescue backend instructions

- This repository owns only Django, PostgreSQL domain code, migrations, Admin, backend tests and backend documentation. The independent frontend is https://github.com/anhphu24/food-rescue-frontend.
- Branch policy: `master` is the active development branch and tracks `origin/master`. Commit and push verified development work there. `main` remains the owner-approved default branch; promote `master` to `main` only through a Pull Request approved by the Project Owner. Never push directly to `main`.
- Read README.md, docs/BUSINESS_REQUIREMENTS.md and .ai-team/PROJECT_MEMORY.md before changing behavior. O-01, O-02 and O-09 are confirmed; preserve the deferred parts of O-03 through O-11.
- Use config.settings_greenfield and the guarded local PostgreSQL databases for development. Keep real credentials, data, SQLite checkpoints and generated files out of Git.
- Preserve server-side authentication, Membership authorization, integrity, transactions and coupon reuse protection. Coupon acquisition does not hold inventory. Do not restore order, reservation or pickup behavior.
- The versioned Django REST API serves the independent React frontend. Verify the actual browser-to-PostgreSQL path before claiming an end-to-end flow.
- Run proportionate Django and PostgreSQL checks. Do not commit, push, deploy or change production data without explicit authorization.

## Local verification

- Use `python scripts/verify_local.py --mode full` from this repository; other modes are `backend`, `frontend`, `focused` and `browser`. It works on Windows and Linux, reuses the project test helper and npm scripts, and writes detailed logs plus concise JSON/Markdown summaries under ignored `artifacts/verification/`.
- Local Django tests are permitted only after the runner verifies the existing `test_food_rescue_phase2_dev` database, owner, loopback connection and exact Django TEST target. It runs with `--keepdb` and disables Gemini/Tavily providers. Never point tests at a persistent application database.
- `focused` requires `--backend-target api.test_phase34b` and/or `--frontend-test-file src/api/acquisition.test.ts`. `browser` reports `NOT_RUN` until a real E2E runner and its isolated Django database bootstrap are verified; do not substitute a simple HTTP smoke for browser acceptance.
- `scripts/run_ci.sh` remains for GitHub Actions' disposable PostgreSQL service and runs the complete Django suite. Independent QA and the phase acceptance gate remain mandatory.

## Codex agent team

- The main Codex thread owns scope, handoffs, and final acceptance. Work directly for small tasks and keep at most two delegated threads open. Use project_pm only for explicitly delegated coordination.
- Use project_backend_dev for scoped backend work, project_ba for unresolved requirements, and project_senior_dev for substantial design review. For cross-repository work, the PM agrees the API contract first and assigns separate owners; treat the sibling checkout as out of write scope unless the Project Owner explicitly includes it.
- Use project_qa_tester independently after delegated implementation; report PASS, FAIL, or NOT RUN with evidence. Use project_cost_controller for read-only usage review when needed; report unavailable usage as unknown, never zero. Keep personal Codex settings, hooks, and usage data out of Git.
