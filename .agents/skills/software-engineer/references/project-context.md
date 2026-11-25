# Current Food Rescue backend context

Verify this summary against this repository's AGENTS.md, README.md, docs/BUSINESS_REQUIREMENTS.md, and source before each change.

- This repository owns the independent Django/PostgreSQL backend. The customer and store UI lives in the separate food-rescue-frontend repository.
- Active Django applications are accounts, stores, catalog, recipes, and coupons. Preserve their standard scaffold files, migrations, authentication, Django Admin, and server-side Membership permissions.
- Development uses guarded config.settings_greenfield and config.urls_greenfield with local PostgreSQL. The only current HTTP route is Django Admin at /admin/. There is no REST API or connected React-to-database workflow yet.
- The confirmed direction is product discovery -> recipe-based ingredient set -> discount coupon -> cashier redemption. Coupon issuance does not reserve inventory. Do not restore reservation, order, or pickup flows.
- O-01 through O-11 in docs/BUSINESS_REQUIREMENTS.md are deferred. Treat current behavior as a provisional MVP baseline, not approved production policy. Do not invent coupon, price, stock, or POS rules.
- Preserve transaction integrity, coupon reuse protection, and PostgreSQL-specific concurrency evidence. The existing backend regression baseline is 25 tests against the dedicated PostgreSQL test database.
- Legacy SQLite checkpoints remain outside both repositories. Production PostgreSQL deployment, backup, and rollback still need a separate design.
- Phase 3 will first define database and API contracts. Implement REST endpoints only when requested, then test frontend -> API -> service -> PostgreSQL -> frontend feedback end to end.
