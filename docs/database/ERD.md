# Entity relationship diagram

```mermaid
erDiagram
    User ||--o| Profile : has
    User ||--o{ Membership : assigned
    Chain ||--o{ Branch : owns
    Chain ||--o{ ProductMaster : catalogs
    Branch ||--o{ Membership : scopes
    ProductMaster ||--o{ ProductImage : has
    ProductMaster ||--o{ StoreLot : stocks
    Branch ||--o{ StoreLot : holds
    Recipe ||--o{ RecipeIngredient : requires
    ProductMaster ||--o{ RecipeIngredient : referenced
    User ||--o{ RecipeSet : creates
    Branch ||--o{ RecipeSet : selected
    Recipe ||--o{ RecipeSet : inspires
    RecipeSet ||--o{ RecipeSetItem : contains
    StoreLot ||--o{ RecipeSetItem : selected
    Branch ||--o{ CouponTemplate : offers
    CouponTemplate ||--o{ CustomerCoupon : issues
    User ||--o{ CustomerCoupon : acquires
    CustomerCoupon ||--o| CouponRedemption : redeemed
    User ||--o{ CouponRedemption : verifies
    CustomerCoupon ||--o{ AuditLog : audited
```

`CouponRedemption` is a one-to-one terminal record. No order, reservation, hold, payment, or delivery entity exists in the greenfield schema.
