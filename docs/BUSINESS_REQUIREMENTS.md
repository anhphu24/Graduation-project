# Food Rescue — yêu cầu nghiệp vụ dự thảo (Phase 2.7.1)

**Trạng thái:** DRAFT. Phase 2.7.2 **DEFERRED** theo quyết định Project Owner, không phải FAILED. **Ngày rà soát:** 2026-11-25. Tài liệu này mô tả hướng sản phẩm và khoảng cách với mã hiện tại; các giá trị, điều kiện và API gắn nhãn *đang chạy trong demo* hoặc *đề xuất* không phải quy tắc đã được duyệt. O-01–O-11 vẫn mở để nhóm dự án quyết định sau MVP. Không có thay đổi ứng dụng, schema hay migration trong phase phân tích.

## 1. Mục tiêu và ranh giới

### Đã xác nhận

- Giảm lãng phí thực phẩm bằng cách giúp khách khám phá nguyên liệu tại cửa hàng, chọn công thức/bộ nguyên liệu và sử dụng coupon giảm giá khi mua tại quầy.
- Luồng mục tiêu: **khám phá sản phẩm → gợi ý công thức → bộ nguyên liệu theo công thức → coupon → xác minh tại quầy**.
- Lấy coupon **không** đặt chỗ, giữ hàng, trừ tồn kho hoặc tạo đơn hàng. Khách tự lấy hàng tại cửa hàng; không có đặt trước, nhận hàng theo đơn, giao hàng hoặc thanh toán trực tuyến trong phạm vi hiện tại.
- Giữ giao diện tiếng Nhật 17 màn hình đã duyệt. React và Django hiện tách biệt về runtime: React dùng mock trong `localStorage`; Django chỉ có Admin và các service/model PostgreSQL. REST API là công việc tương lai.

### Chưa được xác nhận

Mục tiêu kinh doanh định lượng (tỷ lệ giảm lãng phí, tỷ lệ mua bộ, giá trị coupon, số người dùng), cách tạo gợi ý AI, chính sách giá/thuế, điều kiện nhận và dùng coupon, mức độ cập nhật tồn kho, POS và quy trình ngoại lệ. Không suy ra các quy tắc đó từ số liệu hiển thị trong mock.

## 2. Vai trò và trách nhiệm

| Vai trò | Trách nhiệm trong hướng sản phẩm | Tình trạng hiện tại |
|---|---|---|
| Khách hàng | Xem cửa hàng/sản phẩm, công thức, bộ nguyên liệu, coupon; tự lấy hàng và trình coupon tại quầy | C01–C10 là demo; C10 đăng nhập giả lập, chưa nối Django |
| Nhân viên cửa hàng/thu ngân | Quản lý sản phẩm/lô theo quyền, đối chiếu coupon và hiện vật, ghi nhận dùng coupon | S01–S06 là demo; backend có `Membership` và service redemption nhưng chưa có API |
| Quản lý chuỗi/cửa hàng | Quản lý phạm vi cửa hàng, catalog, chiến dịch và nhân viên theo quyền được cấp | `Membership` có phạm vi chain/branch; phân cấp thao tác chi tiết chưa chốt |
| Django Admin | Quản trị dữ liệu backend trong môi trường được cấp quyền | Đang có `/admin/`; không phải giao diện khách/thu ngân |
| Hệ thống gợi ý AI, POS | Nguồn gợi ý hoặc hệ thống xác nhận giao dịch nếu được duyệt sau này | Chưa tích hợp; mọi trạng thái “AI/POS online” trong demo không chứng minh kết nối thật |

**Ranh giới quyền:** frontend có thể hiển thị vai trò nhưng không được là nguồn quyết định quyền. Backend hiện kiểm tra `Membership` khi redeem; hợp đồng quyền cho các thao tác tương lai phải được chốt riêng.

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
- **Hiện trạng:** S02/S02-B tạo ProductMaster mock; S03 quản lý StoreLot mock và có thao tác giảm hàng loạt 50%; S04 tạo campaign mock với giới hạn/ngày và giả lập đồng bộ POS; S06 hiển thị cấu hình POS/nhân viên mock. Các số và thao tác này **chưa** là quy tắc sản xuất. Backend có `ProductMaster`, `StoreLot`, `Membership`, `CouponTemplate`, nhưng chưa có API hay đầy đủ trường/luồng của màn hình.

### UC-S02 — Xác minh coupon tại quầy

- **Điều kiện trước dự kiến:** nhân viên đã xác thực, có quyền với branch, khách trình mã coupon, có sản phẩm thực tế để đối chiếu.
- **Luồng chính:** (1) tra mã; (2) xem trạng thái, cửa hàng áp dụng và điều khoản; (3) xác nhận hiện vật theo quy trình được phê duyệt; (4) xác nhận dùng coupon; (5) nhận kết quả hoặc lỗi rõ ràng.
- **Ngoại lệ:** mã không tồn tại, sai cửa hàng, hết hạn, đã dùng, thiếu hàng, yêu cầu lặp, lỗi mạng/POS. Quy trình chiết khấu trên POS và việc ghi nhận thất bại ở bước nào vẫn mở.
- **Hiện trạng:** S05 kiểm tra token/cửa hàng/thời hạn/trạng thái và các ô hiện vật trong mock. Backend `redeem_coupon` có khóa hàng, `request_key`, quyền `Membership`, kiểm tra branch/hết hạn/dùng lại; **không** nhận bằng chứng kiểm tra từng món và **không** kết nối POS hay tính số tiền thanh toán.

## 5. Vòng đời recipe set và coupon

| Giai đoạn | Hiện có | Quyết định còn thiếu |
|---|---|---|
| Gợi ý công thức | Frontend hiển thị mock; backend `Recipe.source` có `ai`/`editorial` nhưng chưa có service sinh AI | Nguồn công thức, kiểm duyệt, độ mới và cách đối chiếu với sản phẩm thực tế |
| Chọn bộ nguyên liệu | Frontend giữ lựa chọn tạm; backend `RecipeSet` + `RecipeSetItem` lưu customer/branch/recipe/lot/quantity, không giữ hàng | Khi nào tạo RecipeSet, món bắt buộc/tùy chọn, thay thế món, snapshot giá và xử lý lô hết hàng |
| Tạo ưu đãi | Frontend `StoreCouponCampaign` mock; backend `CouponTemplate` theo branch/giá trị/khoảng hiệu lực | Quan hệ campaign/template với recipe set và sản phẩm; quyền duyệt/phát hành |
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
| BR-04 | React và Django hiện chưa kết nối | Không trình bày kết quả demo như xác nhận từ PostgreSQL hoặc POS |

### Hành vi kỹ thuật hiện có, **chưa mặc nhiên là chính sách kinh doanh đã duyệt**

- Backend: coupon một lần cho mỗi cặp customer/template; snapshot điều khoản bất biến; một `CouponRedemption` cho mỗi coupon; branch/staff Membership; kiểm tra hạn; request key và transaction chống dùng lặp. Cần PM xác nhận chính sách này trước khi công bố cho khách.
- Frontend: ngưỡng 3 món, giảm ¥100, nhãn hạn “hôm nay”, giới hạn theo ngày, giảm lô hàng loạt 50%, giá/thuế làm tròn trong JS, mã `FR-2025-...`, trạng thái POS và mô phỏng quét/đồng bộ. Đây là dữ liệu/quy trình demo; không được dùng làm thông số API mặc định.
- Backend cho JAN trống và kiểm tra định dạng 8/13 chữ số; frontend hiện yêu cầu JAN hợp lệ theo check digit khi tạo sản phẩm. Cần quyết định chính sách đăng ký hàng không có JAN và mức xác thực mã.

**Tiêu chí QA sau khi chốt quy tắc:** kiểm tra luồng thành công, không đủ điều kiện, sai cửa hàng, hết hạn, dùng lại, khách/nhân viên không có quyền, tồn kho thay đổi, yêu cầu lặp và lỗi tích hợp. Các ca về giá/POS chỉ viết sau khi quy tắc được phê duyệt.

## 7. Mô hình cũ và mới; quyết định giữ/sửa/bỏ

| Năng lực | Mô hình cũ | Hướng mới và đánh giá |
|---|---|---|
| Đặt/nhận hàng | Khách đặt trước, tạo order, giữ tồn kho, lấy hàng theo đơn | **Bỏ khỏi phạm vi mới.** App `reservations` và model Order đã được gỡ khỏi runtime; không khôi phục |
| Catalog, lô, tồn kho | Có thể dùng để kiểm tra khả năng đặt chỗ | **Giữ, cần điều chỉnh hợp đồng dữ liệu.** Hiển thị và quản lý hàng thực tế; coupon không trừ tồn kho |
| Công thức/AI | Không phải trung tâm của order | **Giữ và làm rõ.** C04 là mock; backend mới có dữ liệu Recipe, chưa có thuật toán AI |
| Recipe set | Thay cho giỏ/order? | **Giữ khái niệm, cần định nghĩa.** Backend đã có RecipeSet/Item nhưng thời điểm tạo và liên kết coupon chưa rõ |
| Coupon | Có thể từng gắn với order | **Giữ, cần chốt điều kiện và quan hệ recipe set.** Backend có service phát hành/dùng một lần; frontend demo khác định dạng mã và điều kiện |
| Thu ngân/POS | Có thể phục vụ hoàn tất pickup/order | **Giữ xác minh coupon tại quầy; POS là yêu cầu mở.** Không coi banner “online/đồng bộ” trong mock là kết nối thật |
| Auth, quyền, audit | Có thể tái dùng | **Giữ.** Backend auth/Membership/AuditLog là nền tảng; cần hợp đồng API và phân vai cụ thể |

### Models bị tác động khi thiết kế tiếp

| Model hiện có | Giữ/đánh giá | Khoảng cách cần quyết định trước migration |
|---|---|---|
| `accounts.Profile`, `stores.Chain/Branch/Membership` | Giữ | Phân vai customer/staff/manager, phạm vi hành động qua API, khách vãng lai |
| `catalog.ProductMaster/ProductImage/StoreLot` | Giữ | JAN tùy chọn, giá/thuế, vị trí kệ, tính mới của tồn kho, trường mock nào thực sự cần lưu |
| `recipes.Recipe/RecipeIngredient/RecipeSet/RecipeSetItem` | Giữ, cần làm rõ | Gợi ý AI, món bắt buộc/tùy chọn, liên kết lô và snapshot bộ; không thêm hold |
| `coupons.CouponTemplate/CustomerCoupon/CouponRedemption/AuditLog` | Giữ, cần làm rõ | Liên kết với bộ công thức, điều kiện/giảm giá, mã token, hạn, quyền, đối chiếu hiện vật và kết quả POS |
| `Order/Reservation/Pickup/InventoryHold` | Không có trong schema hiện hành | Không tạo lại nếu không có quyết định mới của Owner |

### Bề mặt API tương lai bị ảnh hưởng — **đề xuất thảo luận, chưa phải hợp đồng hoặc endpoint đã triển khai**

| Nhóm API | Mục đích | Quyết định phụ thuộc |
|---|---|---|
| Auth/profile/store scope | Phiên khách/nhân viên, cửa hàng được xem/quản lý | Cách xác thực, CSRF, khách vãng lai, Membership |
| Store/product/lot read | Tìm sản phẩm và lô theo branch, tình trạng/giá/ảnh | Độ mới dữ liệu, hàng hết, phân trang, giá/thuế |
| Recipe suggestion/detail | Gợi ý công thức từ sản phẩm/lô, xem nguyên liệu | AI thật hay editorial, nguồn dữ liệu, fallback |
| Recipe set create/read | Ghi lựa chọn bộ nguyên liệu nếu cần | Thời điểm tạo, snapshot, thay món, không giữ tồn kho |
| Coupon offer/issue/list/detail | Xem điều kiện, lấy và trình coupon | Eligibility, liên kết recipe set, định dạng token, hạn và lặp |
| Store catalog/lot/campaign management | Các thao tác S02–S04/S06 | Quyền, phê duyệt, kiểm toán, đồng bộ bên ngoài |
| Cashier verify/redeem | Tra mã và ghi nhận dùng một lần | Kiểm tra hiện vật, idempotency, lỗi POS, hoàn tác |

Chỉ dành namespace `/api/` cho giai đoạn sau; không xác lập URI, payload hoặc hành vi lỗi cho đến khi các quyết định phụ thuộc được duyệt. Không có API hiện tại trong `config/urls_greenfield.py`.

## 8. Yêu cầu còn mở cần nhóm dự án phê duyệt

| ID | Câu hỏi cần quyết định | Lý do ảnh hưởng |
|---|---|---|
| O-01 | Bộ công thức gồm tối thiểu/đúng bao nhiêu món? Món chính và món đề xuất có bắt buộc không? Có thay thế được không? | Eligibility, RecipeSet, UI C05–C06 |
| O-02 | Coupon là số tiền cố định hay phần trăm; tính trên món nào, trước/sau giảm giá tại kệ và thuế; quy tắc làm tròn? | Giá hiển thị, schema, thu ngân/POS |
| O-03 | Một khách được lấy bao nhiêu coupon cho một ưu đãi/bộ/ngày? Coupon có gắn cứng với RecipeSet không? | Unique constraint hiện có, phát hành idempotent |
| O-04 | Thời hạn coupon, cửa hàng áp dụng, hủy/đổi cửa hàng, hết hàng và điều kiện dùng lại là gì? | Backend snapshot, S05 và trạng thái C07–C08 |
| O-05 | RecipeSet được lưu lúc nào; có cần đăng nhập để xem/tạo/lấy coupon? | Auth, dữ liệu khách, API và model |
| O-06 | Nguồn AI recipe, cách kiểm duyệt, thông tin dinh dưỡng/CO₂ và fallback khi không gợi ý được? | C04, `Recipe.source`, độ tin cậy nội dung |
| O-07 | Thu ngân xác nhận từng món bằng mắt hay quét JAN? Ai chịu trách nhiệm khi sai/thiếu món? | S05, audit, quyền và chống gian lận |
| O-08 | POS có tích hợp không; nếu có, hệ thống nào quyết định số tiền, thời điểm ghi USED, lỗi mạng, hoàn tác và đối soát? | Tính đúng giao dịch, endpoint redeem, yêu cầu vận hành |
| O-09 | Có cho đăng ký ProductMaster không có JAN không; ai sửa catalog dùng chung và ai duyệt campaign? | S02/S02-B/S04, model và Membership |
| O-10 | Dữ liệu tồn kho là tham khảo hay thời gian thực; cập nhật từ đâu, xử lý lô hết hàng/đổi giá thế nào? | C02/C05, StoreLot, coupon đã cấp |
| O-11 | Có giữ tính năng mock như giới hạn coupon/ngày, giảm đồng loạt 50%, cấp bậc/điểm thưởng, bản đồ và chỉ số CO₂ trong sản phẩm thật không? | Tránh đưa demo thành nghiệp vụ chưa duyệt |

## 9. Lộ trình MVP tạm thời và điểm dừng nghiệp vụ

Project Owner cho phép tiếp tục phát triển kỹ thuật trước khi nhóm dự án chốt O-01–O-11. **Giả định tạm thời cho MVP** là dùng dữ liệu và hành vi hiện có làm baseline kỹ thuật để nối luồng khám phá sản phẩm → công thức → bộ nguyên liệu → coupon → xác minh tại quầy. Những con số và quy tắc trong frontend mock hoặc backend hiện tại chỉ là hành vi thực thi tạm thời, **không** phải chính sách sản phẩm được phê duyệt. Không thêm mặc định cho điều kiện coupon, tính giảm giá, giữ tồn kho hay POS. Mọi quy tắc còn mở cần được đặt ở lớp nghiệp vụ/hợp đồng riêng, có thể sửa và kiểm thử mà không phải dựng lại toàn hệ thống.

Thứ tự công việc: (1) tách frontend/backend thành hai repository hiện có và thiết lập VS Code multi-root; (2) thiết kế database và API trên baseline hiện có; (3) triển khai Django REST Framework và Swagger/OpenAPI; (4) tích hợp frontend/backend và kiểm thử end-to-end; (5) xin quyết định O-01–O-11 để tinh chỉnh nghiệp vụ; (6) chuẩn bị phát hành. Thiết kế schema/API phải ghi rõ phụ thuộc vào quyết định còn mở, tránh biến dữ liệu demo thành chính sách âm thầm.

**Bất biến không được hoãn:** xác thực, phân quyền server-side, toàn vẹn dữ liệu, transaction/idempotency và chống dùng coupon lặp. Việc lấy coupon không giữ hoặc trừ hàng; không khôi phục order/reservation/pickup. Không được tuyên bố luồng mua thật, POS hay AI thật đã hoạt động khi chỉ có mock.

## Phụ lục — Bằng chứng và tài liệu cần đồng bộ sau khi duyệt

- Frontend: [SCREEN_MAPPING.md](https://github.com/anhphu24/food-rescue-frontend/blob/main/docs/SCREEN_MAPPING.md), [AppContext.tsx](https://github.com/anhphu24/food-rescue-frontend/blob/main/src/context/AppContext.tsx), [foodRescueLogic.ts](https://github.com/anhphu24/food-rescue-frontend/blob/main/src/utils/foodRescueLogic.ts), and the 17 screens in the frontend repository. These links target the repository after publication; the local integration branch contains the current files.
- Backend: [`catalog/models.py`](../catalog/models.py), [`recipes/models.py`](../recipes/models.py), [`coupons/models.py`](../coupons/models.py), [`coupons/services.py`](../coupons/services.py), [`stores/permissions.py`](../stores/permissions.py), [`config/urls_greenfield.py`](../config/urls_greenfield.py), [`docs/database/`](database/README.md).
- Hướng dẫn dự án hiện nằm trong [`AGENTS.md`](../AGENTS.md). Các hướng dẫn skill lịch sử vẫn ở checkout monorepo baseline; chúng không định nghĩa quy tắc nghiệp vụ đã duyệt.
- [`.ai-team/PROJECT_MEMORY.md`](../.ai-team/PROJECT_MEMORY.md) đã ghi hướng mới, nhưng chứa lịch sử Phase 2.5/2.6 và cách diễn đạt có thể khiến người đọc hiểu rằng cả luồng AI→coupon đã chạy qua Django. Sự thật hiện tại: Django có model/service phát hành–redeem coupon, còn React chỉ dùng mock. Root `README.md`/`docs/architecture/README.md` cần được rà lại cùng thời điểm để tránh nói quá mức khả năng tích hợp.
