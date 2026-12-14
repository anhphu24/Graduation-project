# Entity relationship diagram

```mermaid
erDiagram
    User ||--o| Profile : has
    User ||--o{ Membership : assigned
    User ||--o{ StaffInvitation : invites
    Chain ||--o{ Branch : owns
    Chain ||--o{ ProductMaster : catalogs
    Branch ||--o{ Membership : scopes
    Branch ||--o{ StaffInvitation : issues
    ProductMaster ||--o{ ProductImage : has
    ProductMaster ||--o{ StoreLot : stocks
    Branch ||--o{ StoreLot : holds
    Branch ||--o{ TimeSaleWindow : configures
    StoreLot ||--o{ TimeSaleWindow : discounted_by
    StoreLot ||--o{ StockMovement : changes
    Branch ||--o{ StockMovement : audited_at
    Recipe ||--o{ RecipeIngredient : requires
    Recipe ||--o{ RecipeStep : describes
    Recipe ||--o{ SavedRecipe : saved_as
    User ||--o{ SavedRecipe : saves
    ProductMaster ||--o{ RecipeIngredient : referenced
    User ||--o{ RecipeSet : creates
    Branch ||--o{ RecipeSet : selected
    Recipe ||--o{ RecipeSet : inspires
    RecipeSet ||--o{ RecipeSetItem : contains
    StoreLot ||--o{ RecipeSetItem : selected
    Branch ||--o{ CouponTemplate : offers
    CouponTemplate ||--o{ CouponTargetProduct : targets
    ProductMaster ||--o{ CouponTargetProduct : eligible
    CouponTemplate ||--o{ CustomerCoupon : issues
    User ||--o{ CustomerCoupon : acquires
    CustomerCoupon ||--o| CouponRedemption : redeemed
    User ||--o{ CouponRedemption : verifies
    CouponRedemption ||--o{ RedemptionItem : contains
    RecipeSetItem ||--o{ RedemptionItem : purchased
    StoreLot ||--o{ RedemptionItem : confirmed
    RedemptionItem ||--o| StockMovement : deducts
    User ||--o{ StockMovement : records
    CustomerCoupon ||--o{ AuditLog : audited
```

`CouponRedemption` is a one-to-one terminal record. No order, reservation, hold, payment, or delivery entity exists in the greenfield schema.
