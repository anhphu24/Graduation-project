# Food Rescue project memory — backend

## Current state
- Phase 2.8 local separation uses existing repositories: public backend `anhphu24/Graduation-project` and private frontend `anhphu24/food-rescue-frontend`. Backend integration branch starts from remote `main` at `6501376162fe3a22325a2c27fd987092a097ea91`; the original monorepo baseline is `14fac60ed892755a602606edb591918c40cd3264`. No push, merge or REST API has been performed.
- Django 5.2 uses guarded `config.settings_greenfield`, PostgreSQL `food_rescue_phase2_dev` and dedicated test database. Current routes expose Admin only. Domain apps: accounts, stores, catalog, recipes, coupons. Migrations and server-side Membership checks are retained.
- Independent React 19/TypeScript/Vite frontend has 17 Japanese TSX screens, lazy route chunks and selective customer draft state. Its browser-local mock data do not access Django or PostgreSQL. Full visual parity and connected end-to-end behavior remain unverified.
- Confirmed flow: product discovery → recipe → ingredient set → coupon → cashier redemption. Coupon acquisition does not reserve stock. Phase 2.7.2 is DEFERRED; preserve O-01–O-11 in `docs/BUSINESS_REQUIREMENTS.md` and treat current values as provisional MVP behavior, not production policy. Keep authentication, authorization, transaction integrity and coupon reuse protection.
- The original checkout retains two ignored legacy SQLite checkpoints with account/profile data. They are outside the separated repositories, not in Git, and await a separate retention decision. No production deployment or PostgreSQL rollback design exists yet.

## Verification and next work
- Phase 2.7 baseline passed TypeScript, 9 frontend regression tests, Vite build, 17 route browser checks on desktop/tablet/phone and 20 aliases. Pixel-level visual equivalence was not established.
- Earlier backend baseline passed guarded system check, migration checks and 25 PostgreSQL regression tests. Re-run these on the separated checkout before publication; do not infer success from the earlier run.
- Next: verify both local repositories independently; publish integration branches only after Project Owner approval; then design database/API contracts, DRF, OpenAPI, integration and end-to-end tests. Business refinement follows team decisions on O-01–O-11.
