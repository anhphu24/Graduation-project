# Food Rescue — yêu cầu nghiệp vụ

**Trạng thái:** Thảo luận các quyết định còn mở của Phase 2.7.2 được hoãn (**DEFERRED**). **Ngày rà soát:** 2026-12-14. React sử dụng Django REST API và PostgreSQL trong môi trường tích hợp. Project Owner đã chốt O-01, O-02, ma trận quyền O-09, việc chỉ công khai recipe đã duyệt và cách tính dashboard từ xác nhận của thu ngân. Những phần còn mở được ghi theo đúng ID bên dưới; hành vi giao diện hoặc dữ liệu thử không phải chính sách sản phẩm.

## レシピ探索・出典・公開の原則（Phase 3.3B）

- 主目的は、店舗で販売可能な食材、特に値引き・期限接近の商品から、実在する料理と調理資料を探すことである。日本料理を優先するが、ベトナム・中国・韓国・イタリア・フランスなどの料理も対象とし、料理の割合は固定しない。
- 承認済みレシピの推薦、出典 URL を確認できる外部資料の候補、AI によるアレンジ・独自案を区別する。外部資料の候補は未審査であり、料理内容や使用食材の一致を保証しない。食材セット・クーポンに利用できるのは、担当者が内容と食品安全性を確認して公開したレシピだけである。
- 外部資料のタイトルと URL は検索元が返した正規ページ情報から取得する。AI が推測した出典や実在性を採用しない。著作権で保護された本文を無断で複製しない。出典に基づくレシピを公開する際は、元の料理名、出典名・URL・利用条件を記録し、料理分野は判別できる場合に記録する。
- Gemini の内部知識はウェブ検索の証拠ではない。現在の無料枠では Gemini API の Google Search grounding を利用できないため、有料機能を有効にしない。外部検索が利用できない場合も、店舗の期限内在庫に合う承認済みレシピを表示する。
- Tavily の検索結果は未審査の資料候補として扱い、取得した出典名・URL を AI の推測で置き換えない。短い検索抜粋は非公開の日本語下書き作成にのみ使用し、全文転載や利用許諾の推測をしない。担当者が出典と利用条件、食材、分量、手順、食品安全性を確認してから公開する。
- 料理名、材料・分量、調理手順、調理時間、人数は公開前に日本語で確認する。外部資料の候補段階では元の資料へのリンクのみを示し、未審査の調理内容をアプリ内の完成レシピとして表示しない。

## 1. Mục tiêu và ranh giới

### Đã xác nhận

- Giảm lãng phí thực phẩm bằng cách giúp khách khám phá nguyên liệu tại cửa hàng, chọn công thức/bộ nguyên liệu và sử dụng coupon giảm giá khi mua tại quầy.
- Luồng mục tiêu: **khám phá sản phẩm → gợi ý công thức → bộ nguyên liệu theo công thức → coupon → xác minh tại quầy**.
- Lấy coupon **không** đặt chỗ, giữ hàng, trừ tồn kho hoặc tạo đơn hàng. Khách tự lấy hàng tại cửa hàng; không có đặt trước, nhận hàng theo đơn, giao hàng hoặc thanh toán trực tuyến trong phạm vi hiện tại.
- Giữ giao diện tiếng Nhật 17 màn hình đã duyệt. React gọi các API `/api/v1/` của Django qua phiên đăng nhập và CSRF; dữ liệu nghiệp vụ được lưu trong PostgreSQL.

### Chưa được xác nhận

Mục tiêu kinh doanh định lượng, quy trình tạo nội dung AI, chi tiết ngoại lệ khi đổi coupon và độ mới của dữ liệu tồn kho vẫn cần nhóm dự án xác nhận. Giá dùng để tính giảm tại quầy là giá đã gồm thuế do thu ngân xác nhận; không tích hợp POS trong phạm vi tốt nghiệp.

## 2. Vai trò và trách nhiệm

| Vai trò | Trách nhiệm trong hướng sản phẩm | Tình trạng hiện tại |
|---|---|---|
| Khách hàng | Xem cửa hàng/sản phẩm, công thức, bộ nguyên liệu, coupon; tự lấy hàng và trình coupon tại quầy | C01–C10 dùng API và phiên Django; dữ liệu thử chỉ nằm trong PostgreSQL tích hợp |
| Nhân viên cửa hàng/thu ngân | Đọc dữ liệu cửa hàng được cấp quyền, đối chiếu coupon và hiện vật, ghi nhận dùng coupon | S01–S06 dùng API; X1 tra cứu coupon, X2 ghi nhận sản phẩm, số lượng và giá đã xác nhận |
| Quản lý chuỗi/cửa hàng | Quản lý cửa hàng, catalog, tồn kho, chiến dịch và nhân viên theo quyền được cấp | Backend dùng `Membership.permission_role` và phạm vi chain/branch theo O-09 đã chốt |
| Django Admin | Quản trị dữ liệu backend trong môi trường được cấp quyền | Đang có `/admin/`; không phải giao diện khách/thu ngân |
| Hệ thống gợi ý | Đưa ra công thức đã lưu và được duyệt phù hợp với hàng tại chi nhánh | Khi Gemini được cấu hình, AI xếp hạng công thức đã duyệt và tạo bản nháp riêng cho quản lý/biên tập viên. Bản nháp chỉ công khai sau khi được kiểm duyệt trong Django Admin; khi AI không khả dụng, hiển thị công thức đã duyệt từ PostgreSQL. POS không thuộc phạm vi tốt nghiệp |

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

### Hiện trạng frontend tích hợp

C01–C03 đọc chi nhánh, sản phẩm và lô qua API; C04 lấy lại công thức đã lưu, được duyệt và phù hợp với hàng hiện có; C05 tạo bộ nguyên liệu qua API; C06 phát hành coupon gắn bộ nguyên liệu; C07/C08 đọc trạng thái coupon từ PostgreSQL. C08 chỉ trình mã cho thu ngân; quyền xác minh và ghi nhận dùng coupon thuộc S05 và được kiểm tra trên server.

## 4. Luồng cửa hàng

### UC-S01 — Quản lý hàng và chương trình

- **Luồng chính dự kiến:** nhân viên được cấp quyền chọn branch, xem catalog, đăng ký/sửa lô hàng, giá bán và tình trạng hàng; quản lý chương trình coupon khi chính sách được duyệt.
- **Điểm cần kiểm tra:** phạm vi chain/branch, ai được sửa catalog dùng chung, thời điểm giá có hiệu lực, số lượng vật lý, ngày hết hạn, xử lý lô hết hàng và thay đổi sau khi coupon đã cấp.
- **Hiện trạng:** S02/S02-B, S03, S04 và S06 sử dụng API quản lý ProductMaster, StoreLot, Membership và CouponTemplate theo quyền O-09. Không mặc định giảm đồng loạt 50%, giới hạn coupon/ngày hoặc đồng bộ POS.

### UC-S02 — Xác minh coupon tại quầy

- **Điều kiện trước dự kiến:** nhân viên đã xác thực, có quyền với branch, khách trình mã coupon, có sản phẩm thực tế để đối chiếu.
- **Luồng chính:** (1) tra mã; (2) xem trạng thái, cửa hàng áp dụng và điều khoản; (3) xác nhận hiện vật theo quy trình được phê duyệt; (4) xác nhận dùng coupon; (5) nhận kết quả hoặc lỗi rõ ràng.
- **Ngoại lệ:** mã không tồn tại, sai cửa hàng, hết hạn, đã dùng, thiếu hàng, yêu cầu lặp và lỗi mạng. Quy trình hoàn tác khi xác nhận nhầm vẫn mở.
- **Hiện trạng:** S05 gọi X1 để tra cứu và X2 để ghi sản phẩm/số lượng/giá đã xác nhận; backend tự tính giảm giá và chống dùng lặp. Dịch vụ `redeem_coupon` cũ vẫn tồn tại cho tương thích nhưng không được nối với X2. Không có tích hợp POS.

## 5. Vòng đời recipe set và coupon

| Giai đoạn | Hiện có | Quyết định còn thiếu |
|---|---|---|
| Gợi ý công thức | React đọc recipe `ai`/`editorial` đã được duyệt và so nguyên liệu bắt buộc với lô còn hàng tại branch; khi có cấu hình Gemini, AI xếp hạng các recipe này. Manager/editor có thể tạo bản nháp AI không công khai | Tiêu chí đánh giá chất lượng nội dung và trách nhiệm kiểm duyệt chi tiết vẫn cần nhóm dự án xác nhận |
| Chọn bộ nguyên liệu | `RecipeSet` + `RecipeSetItem` lưu customer/branch/recipe/lot/quantity qua API, không giữ hàng | Quy tắc thay thế món và xử lý lô hết hàng sau khi chọn |
| Tạo ưu đãi | Manager/editor lập nháp, cập nhật và công bố `CouponTemplate` theo branch và sản phẩm đích | Chính sách phê duyệt riêng nếu nhóm dự án yêu cầu ngoài ma trận quyền O-09 |
| Lấy coupon | API cấp UUID theo bộ nguyên liệu và snapshot điều khoản, hiện giữ một coupon trên mỗi customer/template | Chính sách số lần nhận, khách vãng lai, thời hạn và hủy coupon |
| Xem coupon | React đọc `ACQUIRED/USED/EXPIRED` từ API; backend lưu coupon đã cấp bất biến và bản ghi redemption riêng | Chính sách hủy/đổi coupon và chi tiết ngoại lệ |
| Dùng coupon | Thu ngân xác minh và gửi giá/số lượng đã mua; backend ghi `CouponRedemption` một lần trong transaction và AuditLog | Trách nhiệm khi xác nhận nhầm, lỗi mạng và hoàn tác |

**Không có** model Order, Reservation, Pickup, Payment hoặc InventoryHold trong schema greenfield. `RecipeSetItem.quantity` là lượng mong muốn của bộ, không phải lượng đã giữ.

## 6. Quy tắc nghiệp vụ và tiêu chí chấp nhận

### Quy tắc đã xác nhận

| ID | Quy tắc | Tiêu chí kiểm chứng khi triển khai |
|---|---|---|
| BR-01 | Giá trị sản phẩm là khuyến khích mua nguyên liệu theo công thức bằng coupon để giảm lãng phí | Luồng khách cho phép đi từ sản phẩm tới công thức, bộ nguyên liệu và coupon, không chuyển sang đặt hàng |
| BR-02 | Lấy coupon không giữ/trừ tồn kho và không tạo order/reservation/pickup | Trước/sau thao tác lấy coupon: lượng hàng không đổi, không có bản ghi giữ hàng/đơn hàng |
| BR-03 | Khách tự chọn hàng tại cửa hàng và trình coupon tại quầy | UI/API mô tả rõ đây là mua tại cửa hàng; không có checkout online |
| BR-04 | React gọi Django API cho các thao tác nghiệp vụ; server quyết định quyền và kết quả | Kiểm tra tạo bộ, phát hành coupon, xác minh/đổi tại quầy và đọc lại trạng thái từ PostgreSQL |
| BR-05 | Manager quản lý cửa hàng, nhân viên, sản phẩm, tồn kho và chiến dịch; editor chỉ quản lý sản phẩm, tồn kho và chiến dịch; staff đọc thông tin thuộc phạm vi và xác minh/dùng coupon tại quầy | Backend từ chối vai trò không đủ quyền, khác branch/chain và Membership cũ thiếu role; ProductMaster dùng chung yêu cầu quyền chain-level |
| BR-06 | Chỉ hiển thị công thức `editorial` hoặc `ai` đã được duyệt và đầy đủ; gợi ý theo nguyên liệu còn hàng ở branch | R1/R2/R3 không lộ recipe chưa duyệt; AI1 xếp hạng ID hợp lệ khi có dịch vụ Gemini và báo rõ khi dùng dữ liệu đã lưu; AI2 chỉ lưu bản nháp không công khai |
| BR-07 | Chỉ tính KPI cửa hàng từ lần thu ngân đã xác nhận đủ hàng mua/giá/giảm giá; CO₂ dùng hệ số lưu tại lần xác nhận | Không đếm coupon mới cấp, record cũ thiếu dữ liệu hoặc lần dùng lặp; trả CO₂ unavailable nếu thiếu hệ số |

### Hành vi kỹ thuật hiện có, **chưa mặc nhiên là chính sách kinh doanh đã duyệt**

- Backend: coupon một lần cho mỗi cặp customer/template; snapshot điều khoản bất biến; một `CouponRedemption` cho mỗi coupon; branch/staff Membership; kiểm tra hạn; request key và transaction chống dùng lặp. Quy tắc số lần nhận theo O-03 vẫn cần xác nhận trước khi công bố như chính sách cuối cùng.
- Frontend: chỉ hiển thị điều kiện và giá do API cung cấp; phép tính giảm giá ở S05 là bản xem trước, backend dùng Decimal để kiểm tra giá trị cuối cùng. Không lấy ngưỡng 3 món, giảm ¥100, trạng thái POS hoặc dữ liệu trang trí cũ làm chính sách.
- Backend cho JAN trống và kiểm tra định dạng 8/13 chữ số; frontend hiện yêu cầu JAN hợp lệ theo check digit khi tạo sản phẩm. Cần quyết định chính sách đăng ký hàng không có JAN và mức xác thực mã.

**Tiêu chí QA:** kiểm tra luồng thành công, không đủ điều kiện, sai cửa hàng, hết hạn, dùng lại, khách/nhân viên không có quyền, tồn kho thay đổi, yêu cầu lặp và lỗi tích hợp. Kiểm tra giá đã gồm thuế và số tiền giảm theo O-02; không có ca tích hợp POS.

## 7. Mô hình cũ và mới; quyết định giữ/sửa/bỏ

| Năng lực | Mô hình cũ | Hướng mới và đánh giá |
|---|---|---|
| Đặt/nhận hàng | Khách đặt trước, tạo order, giữ tồn kho, lấy hàng theo đơn | **Bỏ khỏi phạm vi mới.** App `reservations` và model Order đã được gỡ khỏi runtime; không khôi phục |
| Catalog, lô, tồn kho | Có thể dùng để kiểm tra khả năng đặt chỗ | **Giữ, cần điều chỉnh hợp đồng dữ liệu.** Hiển thị và quản lý hàng thực tế; coupon không trừ tồn kho |
| Công thức/AI | Không phải trung tâm của order | **Giữ và làm rõ.** C04 đọc recipe đã duyệt từ PostgreSQL, nhận thứ tự AI khi dịch vụ được cấu hình; việc sinh bản nháp thuộc manager/editor và cần Django Admin duyệt trước khi công khai |
| Recipe set | Thay cho giỏ/order? | **Giữ.** Backend tạo RecipeSet/Item do khách sở hữu, gắn branch/recipe và coupon; không đặt hàng hoặc giữ tồn kho |
| Coupon | Có thể từng gắn với order | **Giữ.** API phát hành coupon gắn RecipeSet, lưu điều kiện tại thời điểm cấp và cho dùng một lần; chính sách số lần nhận còn mở |
| Thu ngân/POS | Có thể phục vụ hoàn tất pickup/order | **Giữ xác minh coupon thủ công tại quầy; không tích hợp POS trong phạm vi tốt nghiệp.** |
| Auth, quyền, audit | Có thể tái dùng | **Giữ.** React dùng phiên Django và CSRF; backend kiểm tra Membership/AuditLog, phân quyền O-09 |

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

Hợp đồng URI, payload, quyền và lỗi của các API đã có nằm trong [API_CONTRACT.md](API_CONTRACT.md). Các chính sách chi tiết còn mở không được suy diễn từ dữ liệu thử hoặc nhãn giao diện.

## 8. Quyết định nghiệp vụ O-01–O-11

| ID | Câu hỏi cần quyết định | Lý do ảnh hưởng |
|---|---|---|
| O-01 | **Đã chốt:** coupon yêu cầu đủ mọi sản phẩm và số lượng được đánh dấu bắt buộc trong mẫu; món tùy chọn không bị ép chọn. Không ấn định số món cố định. Kiểm tra khi phát hành và đối chiếu lại hàng mua tại quầy. | Eligibility, RecipeSet, UI C05–C06, S05 |
| O-02 | **Đã chốt:** tính mức giảm trên số lượng và giá bán đã gồm thuế của sản phẩm đủ điều kiện do thu ngân xác nhận; dùng điều khoản đã lưu khi cấp coupon. Hỗ trợ giảm số tiền cố định hoặc phần trăm, dùng Decimal, làm tròn xuống yên nguyên và không vượt tổng giá trị hàng đủ điều kiện. Số tiền áp dụng phải bằng số hệ thống tính. | Giá hiển thị, coupon snapshot, đối chiếu tại quầy |
| O-03 | Một khách được lấy bao nhiêu coupon cho một ưu đãi/bộ/ngày? Coupon có gắn cứng với RecipeSet không? | Unique constraint hiện có, phát hành idempotent |
| O-04 | Thời hạn coupon, cửa hàng áp dụng, hủy/đổi cửa hàng, hết hàng và điều kiện dùng lại là gì? | Backend snapshot, S05 và trạng thái C07–C08 |
| O-05 | **Đã chốt một phần:** đăng ký customer bằng email/mật khẩu; xem sản phẩm/công thức công khai, tạo/lưu RecipeSet và lấy coupon cần đăng nhập. Chính sách guest/social login và thời điểm lưu bản nháp phía React còn mở. | Auth, dữ liệu khách, API và model |
| O-06 | **Đã chốt một phần:** chỉ công khai recipe `editorial` hoặc `ai` đã được duyệt và đầy đủ. Phase 3.3B cho phép Gemini xếp hạng recipe từ hàng còn tại branch và manager/editor tạo bản nháp AI riêng; bản nháp cần Django Admin duyệt trước khi công khai. Khi dịch vụ không sẵn sàng, hiển thị recipe đã lưu với nhãn rõ ràng. Tiêu chí kiểm duyệt nội dung chi tiết vẫn cần nhóm dự án chốt. | C04, `Recipe.source`, độ tin cậy nội dung |
| O-07 | **Đã chốt một phần:** thu ngân đối chiếu thủ công sản phẩm khách mua; trách nhiệm khi sai/thiếu món và quy trình ngoại lệ vẫn cần quyết định. | S05, audit, quyền và chống gian lận |
| O-08 | **Đã chốt một phần:** không tích hợp POS trong phạm vi tốt nghiệp; thời điểm xác nhận, xử lý lỗi mạng, hoàn tác và đối soát ngoại lệ vẫn cần quyết định. | Tính đúng giao dịch, endpoint redeem, yêu cầu vận hành |
| O-09 | **Đã chốt:** sản phẩm mới cần JAN; dữ liệu cũ thiếu JAN được giữ. Manager quản lý cửa hàng/nhân viên/sản phẩm/tồn kho/chiến dịch; editor quản lý sản phẩm/tồn kho/chiến dịch; staff đọc dữ liệu trong phạm vi và xác minh/dùng coupon. Membership phải active, tôn trọng phạm vi branch/chain; ProductMaster dùng chung chỉ được ghi bởi manager/editor cấp chain. Vai trò cũ rỗng không có quyền quản lý. | S02/S02-B/S04/S06, Membership và API |
| O-10 | **Đã chốt một phần:** không trừ tồn khi lưu bộ nguyên liệu hoặc cấp coupon; trừ đúng số lượng khách thực mua sau khi thu ngân xác nhận thành công, chống trừ lặp và âm kho. Bán ngoài Food Rescue được điều chỉnh thủ công có lý do. Quy tắc giá tại thời điểm thu ngân xác nhận và đổi lô cùng sản phẩm đã được chốt theo Q34-03/Q34-04; độ mới của số liệu hiển thị và cách xử lý khi không có lô hợp lệ vẫn cần làm rõ. | C02/C05/S03/S05, StoreLot, coupon đã cấp |
| O-11 | **Đã chốt một phần:** dashboard tính kg thực phẩm cứu được từ lượng và trọng lượng sản phẩm đủ điều kiện thu ngân xác nhận; CO₂ dùng hệ số cấu hình đã lưu; doanh thu liên quan là giá bán đủ điều kiện trừ giảm giá thực tế; không đếm coupon chưa dùng hoặc lần dùng lặp. Giới hạn coupon/ngày, giảm đồng loạt 50%, cấp bậc/điểm thưởng và bản đồ vẫn cần quyết định. | Dashboard S01, dữ liệu purchase xác nhận; tránh đưa demo thành nghiệp vụ chưa duyệt |

### Phase 3.4A：時間帯別割引と購入確定後の在庫更新

**確定事項：** レシピセット保存・クーポン発行・券の照合では在庫を減らさない。店舗担当者が現物の商品と数量を確認し、券利用確定が成功したときに限り、確認済み購入数量を一度だけ在庫から減らす。負数在庫、重複減算、店舗をまたぐ更新を禁止し、取引と監査記録を一体として扱う。店外購入の数量変更は理由付きの手動調整として区別し、券利用件数や食品ロス・CO₂・関連売上の集計には含めない。POS、注文、予約、在庫引当は導入しない。

**設計提案：** 店舗別の時間帯と対象商品の有効価格をサーバーで判定し、利用者画面とレジ画面で同じ価格根拠を使用する。発行時に保存したクーポン条件と確認済み購入履歴は保持する。レジ利用確定 API 内で現物ロットを排他ロックし、数量更新と在庫移動履歴を単一の PostgreSQL 取引に保存する。仕様・画面影響・移行計画・受入試験は[Phase 3.4A 設計案](architecture/PHASE34A_PRICING_INVENTORY_DESIGN.md)に記す。

**未決定事項：** 時間帯値引きの対象・計算元・端数、クーポンとの併用、券発行後の価格変更、現物ロットの選択範囲、曜日・深夜の扱い、設定と手動調整の権限。Q34-01〜Q34-07 として設計案に列挙し、Project Owner の承認前に価格計算・在庫減算・DB migration を実装しない。O-01〜O-11 の ID と従来の意味は維持する。

## 9. Lộ trình MVP tạm thời và điểm dừng nghiệp vụ

Project Owner cho phép tiếp tục phát triển kỹ thuật trong khi các phần còn mở của O-03–O-11 được thảo luận sau. O-01/O-02/O-09 và các quyết định từng phần O-05/O-06/O-07/O-08 được áp dụng trong API. Các con số cố định trong dữ liệu thử hoặc hành vi dịch vụ coupon cũ không phải chính sách sản phẩm được phê duyệt.

Phase 3.2 kết nối 17 màn hình React với Django/PostgreSQL và kiểm tra luồng từ bộ nguyên liệu đến thu ngân trong cơ sở dữ liệu tích hợp. Các phần chính sách còn mở cần nhóm dự án chốt trước khi phát hành chính thức; dữ liệu thử không chứng minh giao dịch mua ngoài đời đã hoàn tất.

**Bất biến không được hoãn:** xác thực, phân quyền server-side, toàn vẹn dữ liệu, transaction/idempotency và chống dùng coupon lặp. Việc lấy coupon không giữ hoặc trừ hàng; không khôi phục order/reservation/pickup. Không tuyên bố có POS hoặc đã gọi AI trực tiếp khi nhà cung cấp chưa được cấu hình và xác minh.

## Phụ lục — Bằng chứng và tài liệu cần đồng bộ sau khi duyệt

- Frontend development branch: [SCREEN_MAPPING.md](https://github.com/anhphu24/food-rescue-frontend/blob/master/docs/SCREEN_MAPPING.md), [AppContext.tsx](https://github.com/anhphu24/food-rescue-frontend/blob/master/src/context/AppContext.tsx), [foodRescueLogic.ts](https://github.com/anhphu24/food-rescue-frontend/blob/master/src/utils/foodRescueLogic.ts), and the 17 screens in the frontend repository. `main` is the owner-approved official branch.
- Backend: [`catalog/models.py`](../catalog/models.py), [`recipes/models.py`](../recipes/models.py), [`coupons/models.py`](../coupons/models.py), [`coupons/services.py`](../coupons/services.py), [`stores/permissions.py`](../stores/permissions.py), [`config/urls_greenfield.py`](../config/urls_greenfield.py), [`docs/database/`](database/README.md).
- Hướng dẫn dự án hiện nằm trong [`AGENTS.md`](../AGENTS.md). Các hướng dẫn skill lịch sử vẫn ở checkout monorepo baseline; chúng không định nghĩa quy tắc nghiệp vụ đã duyệt.
- [`.ai-team/PROJECT_MEMORY.md`](../.ai-team/PROJECT_MEMORY.md) ghi các mốc kỹ thuật đã kiểm chứng và các giới hạn của môi trường tích hợp.

## Phase 3.4B：承認済み業務規則（Q34-01～Q34-07）

Project Owner は Q34-01～Q34-07 を承認した。上記 Phase 3.4A の「提案」「未決定」のうち、以下に対応する箇所はこの決定を正本とする。その他の O-01～O-11 の未決定事項を一括承認した意味ではない。

| 決定 | 承認された規則 |
| --- | --- |
| Q34-01 | 時間帯別割引は店舗ごとの在庫ロットに設定し、その時点の `StoreLot.sale_price` を計算元とする。固定額と割合を扱う。 |
| Q34-02 | 先に時間帯別割引を適用し、その後で発行時に保存したクーポン条件を対象商品の購入額へ適用する。 |
| Q34-03 | レジ確定時点の有効販売価格を使用する。券の発行時に保存した条件・値は変更しない。 |
| Q34-04 | 担当店舗内の同一 `ProductMaster` の別ロットを、稼働中・期限内・必要数の在庫あり・券条件を満たす場合に限り、レジ担当者が現物として選択できる。 |
| Q34-05 | 有効日付範囲と Asia/Tokyo の日内反復時間帯を使用する。終了時刻を含まない区間とし、日付をまたぐ時間帯は扱わない。 |
| Q34-06 | 金額は Decimal で計算し、値引きの円未満を切り捨てる。レジ送信単価がサーバーの有効価格と違う場合は確定を拒否する。 |
| Q34-07 | Manager が時間帯を設定する。Manager・Editor が理由付きの在庫調整を行う。Staff は所属範囲内の購入確認を行う。 |

食材セット作成とクーポン発行では在庫を確保・減算しない。利用確定に成功した実購入数量だけを一度減算し、在庫移動を監査記録として残す。Food Rescue 外の販売・棚卸は券利用と区別した在庫調整として記録し、クーポン利用件数や削減量に加えない。過去の利用記録へ遡って減算しない。POS、注文、予約、配送、オンライン決済は対象外である。
