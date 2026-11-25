# Relationships and ownership

- ProductMaster belongs to one Chain. JAN is optional and unique within a chain when present. Several manual products may have no JAN.
- StoreLot belongs to one Branch and one ProductMaster; normal model writes validate that both use the same Chain. Stock, price, expiry kind and date are on the lot, never on the master.
- ProductImage belongs to ProductMaster and stores a storage key plus metadata. The seed key is illustrative; no image binary is bundled.
- RecipeIngredient links a Recipe to a ProductMaster. RecipeSet belongs to a customer and selected Branch. RecipeSetItem links to a StoreLot and normal model writes reject lots from another branch.
- CouponTemplate belongs to one Branch. CustomerCoupon references it but copies branch identity, terms, discount and expiry at issuance. CouponRedemption points to one CustomerCoupon and records the verifying staff member and request key.
- Membership gives branch scope or chain-wide scope if `branch` is null. The redemption service checks Membership server side. AuditLog records issuance and redemption.

Cross-table chain/branch consistency is enforced by Django validation and the service path, not by a PostgreSQL foreign-key constraint. `bulk_create`, `QuerySet.update`, or raw SQL can bypass model validation; direct writes should be restricted to trusted maintenance code.
