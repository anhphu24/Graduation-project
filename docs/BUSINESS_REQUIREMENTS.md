# Food Rescue — yêu cầu nghiệp vụ dự thảo (Phase 2.7.1)

**Trạng thái:** Yêu cầu nghiệp vụ đang được đồng bộ với Phase 3.1; thảo luận Phase 2.7.2 **DEFERRED**, không phải FAILED. **Ngày rà soát:** 2026-12-02. React vẫn dùng dữ liệu mock và chưa nối REST API. Project Owner đã chốt O-01, O-02, ma trận quyền O-09, việc chỉ công khai recipe đã duyệt và cách tính dashboard từ xác nhận của thu ngân. Những phần còn mở được ghi theo đúng ID bên dưới; hành vi mock không phải chính sách sản phẩm.

## 1. Mục tiêu và ranh giới

### Đã xác nhận

- Giảm lãng phí thực phẩm bằng cách giúp khách khám phá nguyên liệu tại cửa hàng, chọn công thức/bộ nguyên liệu và sử dụng coupon giảm giá khi mua tại quầy.
- Luồng mục tiêu: **khám phá sản phẩm → gợi ý công thức → bộ nguyên liệu theo công thức → coupon → xác minh tại quầy**.
- Lấy coupon **không** đặt chỗ, giữ hàng, trừ tồn kho hoặc tạo đơn hàng. Khách tự lấy hàng tại cửa hàng; không có đặt trước, nhận hàng theo đơn, giao hàng hoặc thanh toán trực tuyến trong phạm vi hiện tại.
- Giữ giao diện tiếng Nhật 17 màn hình đã duyệt. React và Django hiện tách biệt về runtime: React dùng mock trong `localStorage`; Django có các API `/api/v1/` dùng PostgreSQL, nhưng frontend chưa tích hợp.

### Chưa được xác nhận

Mục tiêu kinh doanh định lượng (tỷ lệ giảm lãng phí, tỷ lệ mua bộ, giá trị coupon, số người dùng), cách tạo gợi ý AI, chính sách giá/thuế, điều kiện nhận và dùng coupon, mức độ cập nhật tồn kho, POS và quy trình ngoại lệ. Không suy ra các quy tắc đó từ số liệu hiển thị trong mock.

## 2. Vai trò và trách nhiệm

| Vai trò | Trách nhiệm trong hướng sản phẩm | Tình trạng hiện tại |
|---|---|---|
| Khách hàng | Xem cửa hàng/sản phẩm, công thức, bộ nguyên liệu, coupon; tự lấy hàng và trình coupon tại quầy | C01–C10 là demo; C10 đăng nhập giả lập, chưa nối Django |
| Nhân viên cửa hàng/thu ngân | Đọc dữ liệu cửa hàng được cấp quyền, đối chiếu coupon và hiện vật, ghi nhận dùng coupon | S01–S06 vẫn dùng dữ liệu trình duyệt; backend có API đọc thông tin, dashboard và X1/X2 cho thu ngân |
| Quản lý chuỗi/cửa hàng | Quản lý cửa hàng, catalog, tồn kho, chiến dịch và nhân viên theo quyền được cấp | Backend dùng `Membership.permission_role` và phạm vi chain/branch theo O-09 đã chốt |
| Django Admin | Quản trị dữ liệu backend trong môi trường được cấp quyền | Đang có `/admin/`; không phải giao diện khách/thu ngân |
| Hệ thống gợi ý AI | Nguồn gợi ý công thức khi được xác định | Chưa tích hợp; nhãn “AI online” trong demo không chứng minh kết nối thật. POS không thuộc phạm vi tốt nghiệp |

**Ranh giới quyền:** frontend có thể hiển thị vai trò nhưng không được là nguồn quyết định quyền. Backend kiểm tra `Membership` còn hiệu lực theo phạm vi chain/branch cho thao tác quản lý và dùng coupon; vai trò cũ bị thiếu không có quyền quản lý.

## 3. Luồng khách hàng

### UC-C01 — Tìm nguyên liệu và bộ công thức

- **Điều kiện trước:** khách chọn hoặc xem một cửa hàng; sản phẩm/lô hiển thị thuộc cửa hàng đó.
- **Luồng chính:** (1) xem danh sách sản phẩm và giá/tình trạng tham khảo; (2) mở chi tiết; (3) xem gợi ý công thức; (4) chọn công thức và các nguyên liệu trong bộ; (5) xem tóm tắt giá/điều kiện coupon trước khi quyết định lấy coupon.
- **Ngoại lệ cần thiết:** không có sản phẩm/công thức phù hợp, lô hết hàng hoặc hết hạn, dữ liệu thay đổi giữa lúc xem và đến cửa hàng, mã công thức không tồn tại, lỗi tải dữ liệu. Cách xử lý và thông điệp cụ thể cần quyết định trong hợp đồng API.
- **Kết quả:** xem được bộ nguyên liệu; chưa phát sinh đơn hàng hay giữ tồn kho.

### UC-C02 — Lấy và trình coupon

- **Luồng chính dự kiến:** (1) xem đầy đủ điều kiện đã được duyệt; (2) yêu cầu lấy coupon; (3) nhận kết quả và xem coupon trong tài khoản; (4) tự lấy sản phẩm tại cửa hàng; (5) trình mã tại quầy.
- **Ngoại lệ cần quyết định:** khách chưa đăng nhập, coupon không còn hiệu lực, coupon đã lấy, đổi cửa hàng, thiếu món hoặc hết hàng, lỗi mạng. Không cho demo hiện tại quyết định chính sách nhận lại/đổi coupon.
- **Bất biến đã xác nhận:** bước lấy coupon không đổi `StoreLot.quantity` và không tạo reservation/order.

### Bằng chứng hiện trạng frontend

C01–C03 tìm cửa hàng/sản phẩm từ mock; C04 có thẻ công thức tĩnh và nút “làm mới” chỉ mô phỏng; C05 tính tạm tiền từ nguyên liệu được chọn; C06 tạo coupon mock; C07/C08 liệt kê và hiển thị barcode. Một số thẻ C04 dùng ID không có trong `seedData`; C05 fallback sang công thức đầu tiên khi ID không khớp. C08 có nút “dành cho nhân viên” gọi `redeemCoupon(token, true)` ngay trong trang khách, bỏ qua màn hình kiểm tra hiện vật S05. Đây là **lỗ hổng phân vai khi nối backend**, cần xử lý trước tích hợp thật; hiện chỉ là state trình duyệt.

## 4. Luồng cửa hàng

### UC-S01 — Quản lý hàng và chương trình

- **Luồng chính dự kiến:** nhân viên được cấp quyền chọn branch, xem catalog, đăng ký/sửa lô hàng, giá bán và tình trạng hàng; quản lý chương trình coupon khi chính sách được duyệt.
- **Điểm cần kiểm tra:** phạm vi chain/branch, ai được sửa catalog dùng chung, thời điểm giá có hiệu lực, số lượng vật lý, ngày hết hạn, xử lý lô hết hàng và thay đổi sau khi coupon đã cấp.
- **Hiện trạng:** S02/S02-B, S03, S04 và S06 vẫn sử dụng trạng thái mock. Backend có API quản lý ProductMaster, StoreLot, Membership và CouponTemplate với quyền O-09. Giảm đồng loạt 50%, giới hạn coupon/ngày và trạng thái đồng bộ POS hiển thị trong mock không được áp dụng làm quy tắc backend.

### UC-S02 — Xác minh coupon tại quầy

- **Điều kiện trước dự kiến:** nhân viên đã xác thực, có quyền với branch, khách trình mã coupon, có sản phẩm thực tế để đối chiếu.
- **Luồng chính:** (1) tra mã; (2) xem trạng thái, cửa hàng áp dụng và điều khoản; (3) xác nhận hiện vật theo quy trình được phê duyệt; (4) xác nhận dùng coupon; (5) nhận kết quả hoặc lỗi rõ ràng.
- **Ngoại lệ:** mã không tồn tại, sai cửa hàng, hết hạn, đã dùng, thiếu hàng, yêu cầu lặp và lỗi mạng. Quy trình hoàn tác khi xác nhận nhầm vẫn mở.
- **Hiện trạng:** S05 vẫn kiểm tra trong mock trình duyệt. Backend có X1 để tra cứu chỉ đọc và X2 để ghi sản phẩm/số lượng/giá đã xác nhận, tự tính giảm giá và chống dùng lặp. Dịch vụ `redeem_coupon` cũ vẫn tồn tại cho tương thích nhưng không được nối với X2. Không có POS integration.

## 5. Vòng đời recipe set và coupon

| Giai đoạn | Hiện có | Quyết định còn thiếu |
|---|---|---|
| Gợi ý công thức | Frontend hiển thị mock; backend đọc recipe `ai`/`editorial` đã được duyệt và so nguyên liệu bắt buộc với lô còn hàng tại branch; không sinh AI mới | Quy trình tạo/kiểm duyệt nội dung và lựa chọn nhà cung cấp AI tương lai |
| Chọn bộ nguyên liệu | Frontend giữ lựa chọn tạm; backend `RecipeSet` + `RecipeSetItem` lưu customer/branch/recipe/lot/quantity, không giữ hàng | Khi nào tạo RecipeSet, món bắt buộc/tùy chọn, thay thế món, snapshot giá và xử lý lô hết hàng |
| Tạo ưu đãi | Frontend `StoreCouponCampaign` mock; backend cho manager/editor lập nháp, cập nhật và công bố `CouponTemplate` theo branch và sản phẩm đích | Chính sách phê duyệt riêng nếu nhóm dự án yêu cầu ngoài ma trận quyền O-09 |
| Lấy coupon | Frontend tạo mã `FR-2025-...` ngẫu nhiên trong `localStorage`; backend cấp UUID, một coupon trên mỗi customer/template | Điều kiện nhận, số lần nhận, khách vãng lai, định dạng mã/barcode, thời hạn và hủy coupon |
| Xem coupon | Frontend `ACQUIRED/USED/EXPIRED`; backend lưu coupon đã cấp bất biến và bản ghi redemption riêng | Cách tính/trả trạng thái cho API, timezone, dữ liệu nào khách được xem |
| Dùng coupon | Frontend đánh dấu `USED` trong trình duyệt; backend ghi `CouponRedemption` một lần trong transaction và AuditLog | Xác nhận hiện vật, POS/thu ngân, điều kiện thiếu hàng, trạng thái giao dịch lỗi và hoàn tác |

**Không có** model Order, Reservation, Pickup, Payment hoặc InventoryHold trong schema greenfield. `RecipeSetItem.quantity` là lượng mong muốn của bộ, không phải lượng đã giữ.

## 6. Quy tắc nghiệp vụ và tiêu chí chấp nhận

### Quy tắc đã xác nhận

| ID | Quy tắc | Tiêu chí kiểm chứng khi triển khai |
|---|---|---|
| BR-01 | Giá trị sản phẩm là khuyến khích mua nguyên liệu theo công thức bằng coupon để giảm lãng phí | Luồng khách cho phép đi từ sản phẩm tới công thức, bộ nguyên liệu và coupon, không chuyển sang đặt hàng |
| BR-02 | Lấy coupon không giữ/trừ tồn kho và không tạo order/reservation/pickup | Trước/sau thao tác lấy coupon: lượng hàng không đổi, không có bản ghi giữ hàng/đơn hàng |
| BR-03 | Khách tự chọn hàng tại cửa hàng và trình coupon tại quầy | UI/API mô tả rõ đây là mua tại cửa hàng; không có checkout online |
| BR-04 | React và Django hiện chưa kết nối | Backend API đọc/ghi PostgreSQL tồn tại; kết quả mock của React chưa phải xác nhận từ PostgreSQL hoặc POS |
| BR-05 | Manager quản lý cửa hàng, nhân viên, sản phẩm, tồn kho và chiến dịch; editor chỉ quản lý sản phẩm, tồn kho và chiến dịch; staff đọc thông tin thuộc phạm vi và xác minh/dùng coupon tại quầy | Backend từ chối vai trò không đủ quyền, khác branch/chain và Membership cũ thiếu role; ProductMaster dùng chung yêu cầu quyền chain-level |
| BR-06 | Chỉ hiển thị công thức `editorial` hoặc `ai` đã được duyệt và đầy đủ; gợi ý theo nguyên liệu còn hàng ở branch | R1/R2/R3 không lộ recipe chưa duyệt; nút refresh khi tích hợp chỉ đọc/làm mới dữ liệu đã lưu, chưa sinh AI mới |
| BR-07 | Chỉ tính KPI cửa hàng từ lần thu ngân đã xác nhận đủ hàng mua/giá/giảm giá; CO₂ dùng hệ số lưu tại lần xác nhận | Không đếm coupon mới cấp, record cũ thiếu dữ liệu hoặc lần dùng lặp; trả CO₂ unavailable nếu thiếu hệ số |

### Hành vi kỹ thuật hiện có, **chưa mặc nhiên là chính sách kinh doanh đã duyệt**

- Backend: coupon một lần cho mỗi cặp customer/template; snapshot điều khoản bất biến; một `CouponRedemption` cho mỗi coupon; branch/staff Membership; kiểm tra hạn; request key và transaction chống dùng lặp. Quy tắc số lần nhận theo O-03 vẫn cần xác nhận trước khi công bố như chính sách cuối cùng.
- Frontend: ngưỡng 3 món, giảm ¥100, nhãn hạn “hôm nay”, giới hạn theo ngày, giảm lô hàng loạt 50%, giá/thuế làm tròn trong JS, mã `FR-2025-...`, trạng thái POS và mô phỏng quét/đồng bộ. Đây là dữ liệu/quy trình demo; không được dùng làm thông số API mặc định.
- Backend cho JAN trống và kiểm tra định dạng 8/13 chữ số; frontend hiện yêu cầu JAN hợp lệ theo check digit khi tạo sản phẩm. Cần quyết định chính sách đăng ký hàng không có JAN và mức xác thực mã.

**Tiêu chí QA sau khi chốt quy tắc:** kiểm tra luồng thành công, không đủ điều kiện, sai cửa hàng, hết hạn, dùng lại, khách/nhân viên không có quyền, tồn kho thay đổi, yêu cầu lặp và lỗi tích hợp. Các ca về giá/POS chỉ viết sau khi quy tắc được phê duyệt.

## 7. Mô hình cũ và mới; quyết định giữ/sửa/bỏ

| Năng lực | Mô hình cũ | Hướng mới và đánh giá |
|---|---|---|
| Đặt/nhận hàng | Khách đặt trước, tạo order, giữ tồn kho, lấy hàng theo đơn | **Bỏ khỏi phạm vi mới.** App `reservations` và model Order đã được gỡ khỏi runtime; không khôi phục |
| Catalog, lô, tồn kho | Có thể dùng để kiểm tra khả năng đặt chỗ | **Giữ, cần điều chỉnh hợp đồng dữ liệu.** Hiển thị và quản lý hàng thực tế; coupon không trừ tồn kho |
| Công thức/AI | Không phải trung tâm của order | **Giữ và làm rõ.** C04 còn mock; backend cung cấp recipe đã duyệt từ PostgreSQL và không tự sinh nội dung AI mới |
| Recipe set | Thay cho giỏ/order? | **Giữ.** Backend tạo RecipeSet/Item do khách sở hữu, gắn branch/recipe và coupon; không đặt hàng hoặc giữ tồn kho |
| Coupon | Có thể từng gắn với order | **Giữ, cần chốt điều kiện và quan hệ recipe set.** Backend có service phát hành/dùng một lần; frontend demo khác định dạng mã và điều kiện |
| Thu ngân/POS | Có thể phục vụ hoàn tất pickup/order | **Giữ xác minh coupon thủ công tại quầy; không tích hợp POS trong phạm vi tốt nghiệp.** Không coi banner “online/đồng bộ” trong mock là kết nối thật |
| Auth, quyền, audit | Có thể tái dùng | **Giữ.** Backend auth/Membership/AuditLog, phân quyền O-09 và hợp đồng API đã có; React chưa nối |

### Models bị tác động khi thiết kế tiếp

| Model hiện có | Giữ/đánh giá | Khoảng cách cần quyết định trước migration |
|---|---|---|
| `accounts.Profile`, `stores.Chain/Branch/Membership` | Giữ | Phân vai customer/staff/manager, phạm vi hành động qua API, khách vãng lai |
| `catalog.ProductMaster/ProductImage/StoreLot` | Giữ | JAN bắt buộc khi đăng ký sản phẩm mới; bản ghi cũ thiếu JAN được giữ. Giá, vị trí kệ và tình trạng tồn kho được xác minh tại thời điểm ghi/đọc. |
| `recipes.Recipe/RecipeIngredient/RecipeSet/RecipeSetItem` | Giữ, cần làm rõ | Gợi ý AI, món bắt buộc/tùy chọn, liên kết lô và snapshot bộ; không thêm hold |
| `coupons.CouponTemplate/CustomerCoupon/CouponRedemption/AuditLog` | Giữ, cần làm rõ | Liên kết với bộ công thức, điều kiện/giảm giá, mã token, hạn, quyền, đối chiếu hiện vật và kết quả POS |
| `Order/Reservation/Pickup/InventoryHold` | Không có trong schema hiện hành | Không tạo lại nếu không có quyết định mới của Owner |

### Bề mặt API theo luồng nghiệp vụ

| Nhóm API | Mục đích | Quyết định phụ thuộc |
|---|---|---|
| Auth/profile/store scope | Phiên khách/nhân viên, cửa hàng được xem/quản lý | Cách xác thực, CSRF, khách vãng lai, Membership |
| Store/product/lot read | Tìm sản phẩm và lô theo branch, tình trạng/giá/ảnh | Độ mới dữ liệu, hàng hết, phân trang, giá/thuế |
| Recipe suggestion/detail | Gợi ý công thức từ sản phẩm/lô, xem nguyên liệu | AI thật hay editorial, nguồn dữ liệu, fallback |
| Recipe set create/read | Ghi lựa chọn bộ nguyên liệu nếu cần | Thời điểm tạo, snapshot, thay món, không giữ tồn kho |
| Coupon offer/issue/list/detail | Xem điều kiện, lấy và trình coupon | Eligibility, liên kết recipe set, định dạng token, hạn và lặp |
| Store catalog/lot/campaign management | Các thao tác S02–S04/S06 | Quyền, phê duyệt, kiểm toán, đồng bộ bên ngoài |
| Cashier verify/redeem | Tra mã và ghi nhận dùng một lần | Kiểm tra hiện vật, idempotency, lỗi POS, hoàn tác |

Hợp đồng URI, payload, quyền và lỗi của các API đã có nằm trong [API_CONTRACT.md](API_CONTRACT.md). Các chính sách chi tiết còn mở không được suy diễn từ giao diện mock.

## 8. Quyết định nghiệp vụ O-01–O-11

| ID | Câu hỏi cần quyết định | Lý do ảnh hưởng |
|---|---|---|
| O-01 | **Đã chốt:** coupon yêu cầu đủ mọi sản phẩm và số lượng được đánh dấu bắt buộc trong mẫu; món tùy chọn không bị ép chọn. Không ấn định số món cố định. Kiểm tra khi phát hành và đối chiếu lại hàng mua tại quầy. | Eligibility, RecipeSet, UI C05–C06, S05 |
| O-02 | **Đã chốt:** tính mức giảm trên số lượng và giá bán đã gồm thuế của sản phẩm đủ điều kiện do thu ngân xác nhận; dùng điều khoản đã lưu khi cấp coupon. Hỗ trợ giảm số tiền cố định hoặc phần trăm, dùng Decimal, làm tròn xuống yên nguyên và không vượt tổng giá trị hàng đủ điều kiện. Số tiền áp dụng phải bằng số hệ thống tính. | Giá hiển thị, coupon snapshot, đối chiếu tại quầy |
| O-03 | Một khách được lấy bao nhiêu coupon cho một ưu đãi/bộ/ngày? Coupon có gắn cứng với RecipeSet không? | Unique constraint hiện có, phát hành idempotent |
| O-04 | Thời hạn coupon, cửa hàng áp dụng, hủy/đổi cửa hàng, hết hàng và điều kiện dùng lại là gì? | Backend snapshot, S05 và trạng thái C07–C08 |
| O-05 | **Đã chốt một phần:** đăng ký customer bằng email/mật khẩu; xem sản phẩm/công thức công khai, tạo/lưu RecipeSet và lấy coupon cần đăng nhập. Chính sách guest/social login và thời điểm lưu bản nháp phía React còn mở. | Auth, dữ liệu khách, API và model |
| O-06 | **Đã chốt một phần:** chỉ công khai recipe `editorial` hoặc `ai` đã được duyệt và đầy đủ; refresh lấy/sắp xếp recipe đã lưu theo hàng còn tại branch, không gọi AI thật trong Phase 3.1. Quy trình tạo/kiểm duyệt nội dung và AI provider tương lai còn mở. | C04, `Recipe.source`, độ tin cậy nội dung |
| O-07 | **Đã chốt một phần:** thu ngân đối chiếu thủ công sản phẩm khách mua; trách nhiệm khi sai/thiếu món và quy trình ngoại lệ vẫn cần quyết định. | S05, audit, quyền và chống gian lận |
| O-08 | **Đã chốt một phần:** không tích hợp POS trong phạm vi tốt nghiệp; thời điểm xác nhận, xử lý lỗi mạng, hoàn tác và đối soát ngoại lệ vẫn cần quyết định. | Tính đúng giao dịch, endpoint redeem, yêu cầu vận hành |
| O-09 | **Đã chốt:** sản phẩm mới cần JAN; dữ liệu cũ thiếu JAN được giữ. Manager quản lý cửa hàng/nhân viên/sản phẩm/tồn kho/chiến dịch; editor quản lý sản phẩm/tồn kho/chiến dịch; staff đọc dữ liệu trong phạm vi và xác minh/dùng coupon. Membership phải active, tôn trọng phạm vi branch/chain; ProductMaster dùng chung chỉ được ghi bởi manager/editor cấp chain. Vai trò cũ rỗng không có quyền quản lý. | S02/S02-B/S04/S06, Membership và API |
| O-10 | Dữ liệu tồn kho là tham khảo hay thời gian thực; cập nhật từ đâu, xử lý lô hết hàng/đổi giá thế nào? | C02/C05, StoreLot, coupon đã cấp |
| O-11 | **Đã chốt một phần:** dashboard tính kg thực phẩm cứu được từ lượng và trọng lượng sản phẩm đủ điều kiện thu ngân xác nhận; CO₂ dùng hệ số cấu hình đã lưu; doanh thu liên quan là giá bán đủ điều kiện trừ giảm giá thực tế; không đếm coupon chưa dùng hoặc lần dùng lặp. Giới hạn coupon/ngày, giảm đồng loạt 50%, cấp bậc/điểm thưởng và bản đồ vẫn cần quyết định. | Dashboard S01, dữ liệu purchase xác nhận; tránh đưa demo thành nghiệp vụ chưa duyệt |

## 9. Lộ trình MVP tạm thời và điểm dừng nghiệp vụ

Project Owner cho phép tiếp tục phát triển kỹ thuật trong khi các phần còn mở của O-03–O-11 được thảo luận sau. O-01/O-02/O-09 và các quyết định từng phần O-05/O-06/O-07/O-08 được áp dụng trong API. Các con số cố định trong frontend mock hoặc hành vi dịch vụ coupon cũ không phải chính sách sản phẩm được phê duyệt.

Sau Phase 3.1, công việc tiếp theo là kết nối frontend/backend, kiểm thử end-to-end, rồi xin quyết định các phần còn mở để tinh chỉnh nghiệp vụ trước khi phát hành. Trạng thái React mock không được dùng để khẳng định giao dịch thật đã hoàn tất.

**Bất biến không được hoãn:** xác thực, phân quyền server-side, toàn vẹn dữ liệu, transaction/idempotency và chống dùng coupon lặp. Việc lấy coupon không giữ hoặc trừ hàng; không khôi phục order/reservation/pickup. Không được tuyên bố luồng mua thật, POS hay AI thật đã hoạt động khi chỉ có mock.

## Phụ lục — Bằng chứng và tài liệu cần đồng bộ sau khi duyệt

- Frontend: [SCREEN_MAPPING.md](https://github.com/anhphu24/food-rescue-frontend/blob/main/docs/SCREEN_MAPPING.md), [AppContext.tsx](https://github.com/anhphu24/food-rescue-frontend/blob/main/src/context/AppContext.tsx), [foodRescueLogic.ts](https://github.com/anhphu24/food-rescue-frontend/blob/main/src/utils/foodRescueLogic.ts), and the 17 screens in the frontend repository. These links target the repository after publication; the local integration branch contains the current files.
- Backend: [`catalog/models.py`](../catalog/models.py), [`recipes/models.py`](../recipes/models.py), [`coupons/models.py`](../coupons/models.py), [`coupons/services.py`](../coupons/services.py), [`stores/permissions.py`](../stores/permissions.py), [`config/urls_greenfield.py`](../config/urls_greenfield.py), [`docs/database/`](database/README.md).
- Hướng dẫn dự án hiện nằm trong [`AGENTS.md`](../AGENTS.md). Các hướng dẫn skill lịch sử vẫn ở checkout monorepo baseline; chúng không định nghĩa quy tắc nghiệp vụ đã duyệt.
- [`.ai-team/PROJECT_MEMORY.md`](../.ai-team/PROJECT_MEMORY.md) đã ghi hướng mới, nhưng chứa lịch sử Phase 2.5/2.6 và cách diễn đạt có thể khiến người đọc hiểu rằng cả luồng AI→coupon đã chạy qua Django. Sự thật hiện tại: Django có model/service phát hành–redeem coupon, còn React chỉ dùng mock. Root `README.md` cần được rà lại cùng thời điểm để tránh nói quá mức khả năng tích hợp.
