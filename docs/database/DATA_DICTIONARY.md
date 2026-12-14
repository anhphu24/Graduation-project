# Data dictionary

| Field group | Meaning |
|---|---|
| ProductMaster.jan | Optional JAN-8/13 text; null for manual entry; scoped unique to chain |
| ProductMaster.storage, allergens | Storage category and JSON allergen labels |
| ProductImage.storage_key, content_type, alt_text | External/local storage reference and display metadata, not image bytes |
| StoreLot.quantity | Physical on-shelf units at one branch; recipe-set creation and coupon issuance do not change it, while successful cashier redemption deducts actual confirmed quantities |
| StoreLot.regular_price, sale_price | JPY decimal amounts; sale price cannot exceed regular price |
| StoreLot.expiry_date, date_kind | Date and best-before/use-by distinction |
| Recipe.source, generated_at | AI suggestion or editorial origin; recipe content is stored text |
| RecipeIngredient.quantity_label | Human-readable required quantity |
| RecipeSetItem.lot, quantity | Product lot and desired quantity for a selected branch; no hold |
| CouponTemplate.valid_from, valid_until | Offer acquisition window; end is exclusive |
| CustomerCoupon.token | Random UUID shown to cashier as proof of acquisition |
| CustomerCoupon snapshot fields | Issued branch/chain names, title, terms, discount and expiry |
| CouponRedemption.request_key | UUID idempotency key for cashier verification attempt |
| TimeSaleWindow.lot, effective_from/effective_until | Branch-owned target inventory lot and inclusive effective dates; legacy null values do not activate a discount |
| TimeSaleWindow.start_time/end_time, discount_kind/value | Repeated Asia/Tokyo daily interval [start, end) and fixed-JPY or percentage discount from current lot sale price |
| RedemptionItem.confirmed_lot | Actual purchased lot, which may differ from the selected RecipeSetItem lot; null only on pre-migration history |
| RedemptionItem.base_sale_price_snapshot, time_sale_discount_snapshot, price_calculated_at | Checkout-time price evidence, not mutable current catalog prices |
| StockMovement.lot, branch, quantity_delta, quantity_before/after | Signed stock change and the exact before/after quantity; no negative resulting quantity |
| StockMovement.kind, actor, reason, redemption_item, request_key, created_at | Redemption or manual adjustment provenance and idempotency; legacy P6 quantity changes remain auditable during UI transition |
| AuditLog.action, actor, details | Critical operation provenance; no full personal data in details |

Time values are timezone-aware in Django (`Asia/Tokyo` display). Fictional seed users have unusable passwords.
