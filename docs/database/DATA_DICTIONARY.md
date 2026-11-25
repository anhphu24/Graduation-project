# Data dictionary

| Field group | Meaning |
|---|---|
| ProductMaster.jan | Optional JAN-8/13 text; null for manual entry; scoped unique to chain |
| ProductMaster.storage, allergens | Storage category and JSON allergen labels |
| ProductImage.storage_key, content_type, alt_text | External/local storage reference and display metadata, not image bytes |
| StoreLot.quantity | Physical on-shelf units at one branch; coupon actions do not change it |
| StoreLot.regular_price, sale_price | JPY decimal amounts; sale price cannot exceed regular price |
| StoreLot.expiry_date, date_kind | Date and best-before/use-by distinction |
| Recipe.source, generated_at | AI suggestion or editorial origin; recipe content is stored text |
| RecipeIngredient.quantity_label | Human-readable required quantity |
| RecipeSetItem.lot, quantity | Product lot and desired quantity for a selected branch; no hold |
| CouponTemplate.valid_from, valid_until | Offer acquisition window; end is exclusive |
| CustomerCoupon.token | Random UUID shown to cashier as proof of acquisition |
| CustomerCoupon snapshot fields | Issued branch/chain names, title, terms, discount and expiry |
| CouponRedemption.request_key | UUID idempotency key for cashier verification attempt |
| AuditLog.action, actor, details | Critical operation provenance; no full personal data in details |

Time values are timezone-aware in Django (`Asia/Tokyo` display). Fictional seed users have unusable passwords.
