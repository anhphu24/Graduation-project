# Implemented schema

| Django app | Tables/models | Purpose |
|---|---|---|
| Django auth + accounts | User, Profile, PasswordResetThrottle | Existing authentication and profile schema reused |
| stores | Chain, Branch, Membership | Existing chain and branch scope reused |
| catalog | ProductMaster, ProductImage, StoreLot | Chain catalog, image metadata, branch stock and price |
| recipes | Recipe, RecipeIngredient, RecipeSet, RecipeSetItem | AI/editorial recipe metadata and branch-specific chosen lots |
| coupons | CouponTemplate, CustomerCoupon, CouponRedemption, AuditLog | Offers, immutable issued snapshots, single redemption and audit |

Fresh application migrations are `catalog/0001_initial.py`, `recipes/0001_initial.py`, and `coupons/0001_initial.py`. Existing `accounts` and `stores` migrations remain unchanged because they contain reusable tables. The greenfield app list excludes legacy apps, so their migrations and tables are absent from a new Phase 2 database. Django built-in migrations remain unchanged.

`config.settings_greenfield` is the self-contained canonical Django development configuration. It installs only the apps listed above, uses `config.urls_greenfield` for Admin, and requires the exact isolated local PostgreSQL development database with a fixed separate test database. No legacy SQLite setting is imported.
