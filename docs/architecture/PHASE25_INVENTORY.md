# Phase 2.5 dependency inventory and removal record

Historical Phase 2.5 snapshot: the frontend was later converted to native TSX, its 17 page files were renamed, and the non-runtime Stitch HTML was removed with Project Owner approval in Phase 2.7.3. See [`frontend/docs/SCREEN_MAPPING.md`](https://github.com/anhphu24/food-rescue-frontend/blob/main/docs/SCREEN_MAPPING.md) for the current paths and routes.

This inventory was checked against Git status, source imports, Django's installed apps and migration graph before the authorized cleanup. The React and greenfield backend source now has a durable local Git version at `2d68080`. The 2026-11-24 and 2026-11-25 local checkpoints still preserve distinct historical states and the only known local copies of the removed root SQLite file, including legacy account/profile records. They remain pending a separate data-retention decision.

| Decision | Scope | Dependency result |
|---|---|---|
| KEEP | `frontend/src`, both Stitch export trees, 17 `code.html` sources, 16 reference screenshots, `package-lock.json`, local dependencies | `screens.ts` imports all 17 sources. S02-B has no source screenshot. The new React assets were not removed. |
| KEEP | `accounts` and `stores` models, migrations, Admin, auth services and permissions; `catalog`, `recipes`, `coupons` | Greenfield PostgreSQL migration graph contains 25 nodes and no legacy app nodes or dependencies. The original 13 PostgreSQL regression tests remain. |
| KEEP | Eight `docs/database` files and read-only `.github/workflows/ssh-smoke.yml` | Database docs cover the implemented schema; the smoke workflow does not deploy source. |
| REFACTOR | `config/settings_greenfield.py`, `manage.py`, WSGI/ASGI, greenfield URLs, `scripts/run_ci.sh`, CI workflow | One guarded local PostgreSQL development backend, Admin-only URL configuration, explicit 25-test PostgreSQL suite. |
| RETIRE / DELETE | `core/`, `market/`, `products/`, `reservations/`, their old migrations and UI, root `templates/` and `static/`, `accounts/templates/`, `stores/templates/`, obsolete account/store forms, views, URLs, selectors and UI tests | Removed after route/import checks showed no greenfield consumer. They are preserved in the pre-cleanup checkpoint and, for tracked files, Git history. |
| RETIRE / DELETE | Root `db.sqlite3`, old SQLite settings/URLs, SQLite deployment workflow/scripts, static manifest verifier and their tests, obsolete `ops/` source | The canonical settings and CI require PostgreSQL. The root database was removed only after SHA-256 matched the checkpoint copy. No production database or backup was changed. |
| RETIRE / DELETE | Duplicate/generated frontend metadata, redundant UI export copies, old placeholders and obsolete proposal checkpoint | Unused by React and Django; checked before removal. |

## Production boundary

The old deployment workflow and scripts were removed because they backed up SQLite and expected the retired `/health/` route. No production deployment or infrastructure change was executed. There is currently **no deployment path** for the new source; a separate PostgreSQL production settings, static serving and rollback design is required before any release. The read-only SSH smoke workflow is retained for the existing host and does not make this source deployable.

## API boundary

React still uses browser-local mock state. A future Django `/api/` namespace needs authenticated customer/store endpoints, server-side Membership checks, and complete error/loading/empty/success flows. No browser-to-PostgreSQL flow exists today. Coupon acquisition does not reserve stock.

## Verification and recovery

- Before removal: the active import graph had no legacy app imports; the migration graph had 25 nodes, zero legacy nodes and zero dependencies from active app migrations to retired apps.
- After removal: Django system check, migration drift and applied-migration checks passed; 25/25 focused PostgreSQL tests passed, including concurrent coupon redemption. Default test discovery passed 12/12. TypeScript and Vite build passed; the actual Vite screen module mapped 17/17 hash routes and imported 17/17 Stitch HTML sources. Fresh visual browser automation was unavailable on this machine; the earlier Phase 2.5 browser run had rendered all 17 routes.
- The 2026-11-25 checkpoint contains the dirty tracked patch, 88 untracked files, ignored local instructions, SQLite copy, and a hash manifest of the 162 files in the eight removed trees. The older checkpoint captures a different earlier dirty state, local QA screenshots, and configuration history. Neither checkpoint was deleted in Phase 2.6 because its non-Git contents have not been approved for loss.
- See [PHASE25_REMOVED_FILES.md](PHASE25_REMOVED_FILES.md) for the complete tracked-file removal list. Generated caches and local output are excluded from that Git list.
