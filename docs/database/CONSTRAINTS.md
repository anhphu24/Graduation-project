# Constraints and business invariants

| Invariant | Enforcement |
|---|---|
| Optional JAN-8/JAN-13, ASCII numeric | ProductMaster.clean/save; conditional unique `(chain, jan)` in DB |
| One lot code per branch | DB unique `(branch, lot_code)` |
| Nonnegative stock and valid sale price | PositiveIntegerField and DB price checks |
| Product and lot share chain | StoreLot.clean/save |
| Recipe set lot belongs to selected branch | RecipeSetItem.clean/save |
| Coupon acquired at most once per customer/template | DB unique `(template, customer)`; idempotent issuance service |
| Issued terms and store identity fixed | Snapshot fields; CustomerCoupon.save rejects updates; PROTECT references |
| Coupon valid only within time window | Issuance and redemption service checks |
| One redemption per coupon | OneToOne DB unique, transactional row lock on coupon in service |
| Retry does not create a second redemption | Unique request key; same key returns existing redemption |
| Staff authorized for branch | Membership query inside redemption transaction and CouponRedemption model validation |
| Acquisition does not reserve/decrement stock | Issuance service writes only coupon and audit tables |

On PostgreSQL, `select_for_update()` serializes concurrent attempts to redeem the same coupon. Two-thread tests using both the same and distinct request keys passed on the isolated PostgreSQL test database. Model-level immutability and cross-table validation can be bypassed by bulk/raw SQL, so database credentials must be restricted and future write paths must use these services.
