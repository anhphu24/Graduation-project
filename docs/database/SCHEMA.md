# Implemented schema

| Django app | Tables/models | Purpose |
|---|---|---|
| Django auth + accounts | User, Profile, PasswordResetThrottle, SocialIdentity | Authentication and customer profile schema |
| stores | Chain, Branch, Membership, StaffInvitation, TimeSaleWindow | Chain/branch scope, staff invitation and per-lot daily time-sale schedules |
| catalog | ProductMaster, ProductImage, StoreLot, StockMovement | Chain catalog, branch stock and price, auditable stock changes |
| recipes | Recipe, RecipeIngredient, RecipeStep, SavedRecipe, RecipeSet, RecipeSetItem | AI/editorial recipe metadata, preparation, saved recipes and branch-specific chosen lots |
| coupons | CouponTemplate, CouponTargetProduct, CustomerCoupon, CouponRedemption, RedemptionItem, AuditLog | Offers, target conditions, immutable issued snapshots, single redemption, actual purchased lots and audit |

Phase 3.4B adds nullable schedule/price-history fields and the StockMovement table through an additive migration. Historical time slots without discount details remain inactive for pricing; historical purchase records remain unchanged and receive no retroactive stock movement. See [migration plan](MIGRATION_PLAN.md). This document describes the repository schema; the new migration is not authorized for existing application databases.

The historical greenfield migrations began with `catalog/0001_initial.py`, `recipes/0001_initial.py` and `coupons/0001_initial.py`; later additive migrations include the Phase 3.4B time-sale, actual-purchase and stock-movement changes. The app list excludes legacy reservation/order apps. Django built-in migrations remain unchanged.

`config.settings_greenfield` is the canonical guarded Django development configuration. It installs these apps and DRF, exposes Admin and versioned REST API through `config.urls_greenfield`, and accepts named local PostgreSQL development/test targets. No legacy SQLite setting is imported. Phase 3.4B migrations have not been applied to a persistent application database.
