# RetailOps AI

**Nền tảng quản lý bán lẻ thông minh và tự động hóa bằng AI**

*Intelligent Retail Data Platform & AI Automation*

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-087EA4?logo=react&logoColor=white) ![n8n](https://img.shields.io/badge/n8n-Automation-EA4B71?logo=n8n&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

RetailOps AI kết nối **thu thập dữ liệu sản phẩm, quản lý bán hàng và kho, phân tích dữ liệu, trợ lý AI và tự động hóa công việc** trong một hệ thống. Người mua có thể tìm sản phẩm phù hợp với nhu cầu; người quản lý có thể theo dõi hoạt động, yêu cầu báo cáo và kiểm tra website bằng tiếng Việt.

![Giao diện cửa hàng RetailOps AI](docs/images/01-storefront.webp)

*Giao diện cửa hàng: danh mục, tìm kiếm và lọc sản phẩm.*

[Kiến trúc chi tiết](docs/ARCHITECTURE.md) · [Mô hình dữ liệu](docs/DATA_MODEL.md) · [Kết quả kiểm thử](docs/RELEASE_V4.md)

## Mục lục

- [Mục tiêu dự án](#mục-tiêu-dự-án)
- [Giải pháp đề xuất](#giải-pháp-đề-xuất)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Thu thập và xử lý dữ liệu](#thu-thập-và-xử-lý-dữ-liệu)
- [Các chức năng chính](#các-chức-năng-chính)
- [Khó khăn và cách giải quyết](#khó-khăn-và-cách-giải-quyết)
- [Kết quả đạt được](#kết-quả-đạt-được)
- [Công nghệ sử dụng](#công-nghệ-sử-dụng)
- [Hướng dẫn chạy dự án](#hướng-dẫn-chạy-dự-án)
- [Phạm vi và giới hạn](#phạm-vi-và-giới-hạn)

## Mục tiêu dự án

Trong quản lý bán lẻ, thông tin sản phẩm, giá, tồn kho và báo cáo có thể nằm ở nhiều nguồn khác nhau. Nhân viên phải kiểm tra từng nguồn, đối chiếu thông tin và tổng hợp kết quả. Trong khi đó, khách hàng cần tìm sản phẩm nhanh và người quản lý cần biết tình hình hoạt động mà không phải tự thực hiện nhiều thao tác kỹ thuật.

RetailOps AI được xây dựng với bốn mục tiêu:

- Tự thu thập và chuẩn hóa dữ liệu sản phẩm từ các nguồn công khai được cấu hình.
- Xây dựng hệ thống bán hàng và quản lý kho sử dụng chung một nguồn dữ liệu.
- Ứng dụng AI để tìm kiếm, tư vấn sản phẩm và hiểu yêu cầu quản trị bằng ngôn ngữ tự nhiên.
- Tự động hóa việc tổng hợp báo cáo, kiểm tra hệ thống và gửi thông tin sau phê duyệt.

## Giải pháp đề xuất

| Vấn đề | Giải pháp trong RetailOps AI | Giá trị mang lại |
|---|---|---|
| Dữ liệu sản phẩm phân tán, khác định dạng | Tự xây dựng chương trình thu thập, đối chiếu mã vạch và chuẩn hóa dữ liệu. | Dễ tìm, kiểm tra và cập nhật thông tin. |
| Giá và tồn kho dễ thiếu nhất quán | Quản lý tập trung bằng PostgreSQL, FastAPI kiểm tra nghiệp vụ. | Cửa hàng, quản trị và AI sử dụng cùng nguồn thông tin. |
| Khó tìm sản phẩm theo nhu cầu | Trợ lý AI kết hợp tìm từ khóa, tìm theo ý nghĩa và điều kiện giá/tồn. | Người dùng có thể hỏi bằng tiếng Việt thay vì lọc thủ công. |
| Tổng hợp báo cáo mất nhiều thao tác | SQL/Python tính số liệu, n8n điều phối tạo báo cáo. | Báo cáo có cấu trúc, nguồn dữ liệu và lịch sử xử lý. |
| AI có thể hiểu sai hoặc thực hiện việc ngoài ý muốn | Giới hạn tác vụ, xác nhận của người dùng và công cụ OpenClaw có phạm vi rõ ràng. | AI hỗ trợ công việc nhưng không tự ý thay đổi hệ thống. |
| Khó phát hiện lỗi website | Kiểm thử tự động với Playwright, lưu kết quả từng chức năng. | Có bằng chứng để xác định khu vực cần kiểm tra. |

Các giá trị trên là mục tiêu và khả năng kỹ thuật của giải pháp, chưa phải số liệu đo hiệu quả tại doanh nghiệp.

## Kiến trúc hệ thống

### 1. Bức tranh tổng thể

Hệ thống có ba phần chính: **dữ liệu**, **ứng dụng quản lý và bán hàng**, **AI và tự động hóa**. Tất cả dùng chung dữ liệu đã được kiểm tra.

```mermaid
flowchart TD
    A["Nguồn dữ liệu sản phẩm"] --> B["Thu thập và làm sạch<br/>Python"]
    B --> C[("Kho dữ liệu chung<br/>PostgreSQL")]
    C <--> D["Xử lý nghiệp vụ<br/>FastAPI"]
    D <--> E["Website mua sắm<br/>và trang quản trị"]
    D <--> F["Trợ lý mua sắm AI"]
    E --> G["Trợ lý quản trị AI"]
    G --> H["Người dùng xác nhận"]
    H --> I["OpenClaw<br/>Gọi công cụ được phép"]
    I <--> D
    I --> J["n8n<br/>Điều phối công việc"]
    J <--> D
    J --> K["Kiểm thử website"]
    J --> L["Báo cáo quản trị"]
    L --> M["Người quản lý duyệt"]
    M --> N["Gửi Telegram"]
```

**Cách đọc sơ đồ:** dữ liệu được thu thập và xử lý trước khi lưu vào PostgreSQL. FastAPI cung cấp dữ liệu và xử lý các yêu cầu từ website, trang quản trị và AI. Khi nhân viên yêu cầu AI thực hiện một công việc, hệ thống xác nhận yêu cầu rồi dùng OpenClaw gọi công cụ phù hợp. n8n phối hợp các bước tạo báo cáo hoặc kiểm thử. Báo cáo cần được duyệt trước khi gửi Telegram.

Đây là sơ đồ tổng quan theo chức năng; không phải mọi yêu cầu đều đi qua AI, OpenClaw hoặc n8n.

### 2. Vai trò từng thành phần

| Thành phần | Hiểu đơn giản | Công việc đảm nhiệm |
|---|---|---|
| Python, SQL | Bộ phận xử lý dữ liệu | Thu thập, làm sạch, chuẩn hóa và tính số liệu. |
| PostgreSQL | Kho lưu trữ trung tâm | Lưu sản phẩm, giá, tồn kho, đơn hàng, kết quả công việc. |
| FastAPI | Bộ phận xử lý yêu cầu | Kiểm tra quyền và dữ liệu trước khi trả kết quả hoặc xử lý nghiệp vụ. |
| React | Giao diện làm việc | Hiển thị cửa hàng, dashboard và trang quản trị. |
| AI / Groq / Gemini | Bộ phận hiểu ngôn ngữ | Hiểu câu hỏi, đề xuất tác vụ hoặc hỗ trợ diễn đạt câu trả lời. |
| OpenClaw | Cầu nối thực thi công cụ | Tiếp nhận tác vụ đã xác nhận và gọi chức năng hệ thống được phép. |
| n8n | Bộ phận điều phối | Sắp xếp các bước, gọi API, tạo báo cáo và theo dõi lượt thực thi. |
| Playwright | Bộ phận kiểm thử | Tự mở website và kiểm tra các thao tác theo kịch bản. |
| Telegram | Kênh nhận thông tin | Chuyển báo cáo đã duyệt đến người nhận. |

### 3. Vì sao chọn cách thiết kế này?

- **Một kho dữ liệu chung:** không phải đồng bộ nhiều cơ sở dữ liệu độc lập để quản lý cùng một sản phẩm.
- **Một backend chia theo chức năng (modular monolith):** dễ kiểm soát giao dịch và phù hợp với tài nguyên máy cá nhân.
- **AI tách khỏi nghiệp vụ:** AI không tự tính doanh thu, tự thay đổi giá hoặc tự quyết định xuất kho. Số liệu do SQL/Python tính và FastAPI kiểm soát.
- **Tự động hóa có kiểm soát:** OpenClaw giới hạn công cụ, n8n điều phối quy trình và người quản lý giữ quyền phê duyệt.

## Thu thập và xử lý dữ liệu

### Dữ liệu tự thu thập

Chương trình thu thập catalog và giá tham chiếu được xây dựng bằng Python. Các nguồn đã tích hợp hoặc khảo sát gồm Open Food Facts, Open Prices và các nhà bán lẻ tại Việt Nam như Genshai, LOTTE Mart. Chỉ dữ liệu đáp ứng yêu cầu về nhận diện, nguồn và quy cách mới được đưa vào quá trình xét duyệt.

| Nhóm thông tin | Dữ liệu cần thu thập |
|---|---|
| Nhận diện sản phẩm | Mã vạch, tên sản phẩm, thương hiệu và danh mục. |
| Quy cách | Khối lượng, dung tích và đơn vị bán. |
| Giá tham chiếu | Giá quan sát được, đơn vị tiền, nguồn và thời điểm thu thập. |
| Hình ảnh | Đường dẫn ảnh hợp lệ từ nguồn catalog phù hợp. |
| Truy xuất nguồn gốc | Địa chỉ nguồn, thời điểm, mã kiểm tra nội dung và trạng thái xét duyệt. |

### Quy trình xử lý

```mermaid
flowchart TD
    A["API và trang sản phẩm công khai"] --> B["Thu thập bằng Python"]
    B --> C["Kiểm tra mã vạch và quy cách"]
    C --> D{"Thông tin đủ căn cứ?"}
    D -->|Không| E["Đánh dấu thiếu hoặc chờ kiểm tra"]
    D -->|Có| F["Chuẩn hóa và lưu nguồn"]
    F --> G["Xét duyệt catalog và giá"]
    G --> H[("PostgreSQL")]
    H --> I["Website"]
    H --> J["Dashboard"]
    H --> K["Trợ lý AI"]
```

Ví dụ, một chai 350 ml và một chai 500 ml không được coi là cùng một sản phẩm chỉ vì có tên và thương hiệu gần giống nhau. Chương trình kiểm tra mã vạch, quy cách và đơn vị trước khi liên kết giá. Nếu thiếu thông tin, bản ghi được đánh dấu để kiểm tra thêm thay vì tự điền dữ liệu không có căn cứ.

### Kết quả xây dựng catalog

Các số liệu dưới đây là mốc ghi nhận ngày 12/12/2026, không phải số đếm hiện tại:

| Chỉ số | Kết quả |
|---|---:|
| Danh mục sản phẩm xây dựng | **118 SKU** |
| Sản phẩm có giá tham chiếu được ghi nhận | **98/118** |
| Sản phẩm có quy cách | **99/118** |
| Sản phẩm có hình ảnh | **102/118** |
| Sản phẩm có tên tiếng Việt | **115/118** |
| Sản phẩm có thương hiệu | **116/118** |
| Sản phẩm có danh mục | **113/118** |

Trong đó, 98 mức giá bán có căn cứ được duyệt; 20 mức giá còn lại được bổ sung theo giả định có nhãn riêng để vận hành thử nghiệp vụ. Giá giả định không được tính là giá tự thu thập thành công. Dữ liệu kho và đơn hàng phục vụ minh họa được quản lý riêng với dữ liệu nguồn.

Mã nguồn: [Collector](retailops/catalog/collect.py) · [Thu thập giá bán lẻ](retailops/catalog/retail_prices.py) · [Đối chiếu nguồn giá](docs/VIETNAM_PRICE_COVERAGE_2026-12-11.md) · [Nhật ký dữ liệu](docs/PROGRESS.md).

## Các chức năng chính

### 1. Website bán hàng và quản lý kho

Website hiển thị danh mục, giá bán và lượng hàng khả dụng. Nhân viên quản lý sản phẩm, nhà cung cấp, đơn nhập, lô hàng, tồn kho, đơn hàng và kiểm kê trên cùng hệ thống.

```mermaid
flowchart LR
    A["Lập đơn nhập"] --> B["Duyệt"]
    B --> C["Nhận hàng"]
    C --> D["Cập nhật kho"]
    D --> E["Khách đặt hàng"]
    E --> F["Giữ hàng"]
    F --> G["Hoàn tất hoặc trả lại tồn"]
```

Khi có đơn hàng, backend kiểm tra quyền, giá và số lượng có thể bán. Hệ thống lưu lịch sử nhập xuất để đối soát tồn; hàng được giữ cho đơn chưa hoàn tất không được tính như hàng có thể bán tự do.

![Chi tiết sản phẩm](docs/images/16-storefront-product-detail.webp)

*Trang chi tiết sản phẩm: quy cách, giá và tồn khả dụng lấy từ hệ thống.*

![Quản lý tồn kho](docs/images/05-inventory-management.webp)

*Bảng tồn kho: số lượng trong kho, đang giữ và có thể bán.*

### 2. Dashboard và phân tích dữ liệu

Người quản lý theo dõi catalog, tình trạng kho, đơn hàng và các chỉ số theo kỳ. SQL/Python tổng hợp số liệu trước khi giao diện hiển thị; LLM không tự tạo ra các con số.

![Dashboard quản trị](docs/images/04-admin-dashboard.webp)

*Dashboard tổng quan hoạt động và cảnh báo kho.*

![Báo cáo đơn và giá trị](docs/images/18-report-order-value.webp)

*Báo cáo có bộ lọc thời gian. Giá trị nhóm đơn tại thời điểm chụp là 44.100 VND trên dữ liệu minh họa, không phải doanh thu kinh doanh thực tế.*

Hệ thống có thêm phân hệ phân tích dữ liệu lịch sử, nhưng không dùng dữ liệu lịch sử đó làm catalog tự thu thập hoặc cộng chung vào số liệu bán lẻ VND.

### 3. Shopping Assistant — trợ lý tư vấn sản phẩm

**Ví dụ:** khách hàng hỏi "Tìm nước uống dưới 20.000 đồng".

Nếu chỉ dùng một chatbot thông thường, câu trả lời có thể không khớp sản phẩm hoặc giá trong cửa hàng. RetailOps AI tìm dữ liệu liên quan trước, kiểm tra điều kiện rồi trả kết quả từ catalog. Cách này được gọi là RAG; tìm cả từ khóa và ý nghĩa được gọi là Hybrid RAG.

```mermaid
flowchart TD
    A["Khách hỏi bằng tiếng Việt"] --> B["Hiểu nhu cầu và ngân sách"]
    B --> C["Tìm theo từ khóa"]
    B --> D["Tìm theo ý nghĩa"]
    C --> E["Kết hợp kết quả phù hợp"]
    D --> E
    E --> F["Kiểm tra giá và tồn trong PostgreSQL"]
    F --> G["Trả lời và gợi ý sản phẩm"]
```

- Tìm từ khóa giúp nhận diện tên, thương hiệu và mã sản phẩm.
- Tìm theo ý nghĩa giúp tìm thông tin gần với nhu cầu dù cách diễn đạt khác nhau.
- Giá và tồn được đọc lại từ nguồn dữ liệu hiện hành. Nếu mô hình tìm theo ý nghĩa không khả dụng, hệ thống có thể dùng tìm từ khóa.

<p align="center"><img src="docs/images/22-shopping-assistant-rag.webp" width="520" alt="Trợ lý tư vấn nước uống dưới 20000 đồng"></p>

*Minh chứng: trợ lý trả danh sách nước uống theo ngân sách, kèm giá và tồn từ catalog. Ảnh không cho biết chắc chắn lượt này đã sử dụng cả hai phương pháp tìm kiếm hay provider LLM nào.*

<details>
<summary>Chi tiết kỹ thuật Hybrid RAG và giao diện trợ lý</summary>

Hệ thống dùng multilingual-e5-small để chuyển văn bản thành vector 384 chiều, ONNX Runtime để chạy mô hình trên CPU, cosine similarity để so sánh độ gần nghĩa và RRF để kết hợp thứ hạng từ khóa/ngữ nghĩa. Vector tìm kiếm Hybrid RAG được cache trong RAM; vector catalog cho gợi ý cá nhân được lưu chung trong PostgreSQL, không cần vector database riêng. Groq/Gemini hỗ trợ theo cấu hình; các câu hỏi phù hợp có đường trả lời local.

![Giao diện Shopping Assistant](docs/images/03-shopping-assistant.webp)

Mã nguồn: [Shopping retrieval](retailops/store/shopping_retrieval.py) · [Tài liệu AI Shopping](docs/SHOPPING_COPILOT_V3.md).

</details>

### 3.1. Cá nhân hóa trợ lý và tối ưu bộ nhớ

**Mục tiêu:** giúp AI hiểu khách đang cần gì trong cuộc trò chuyện và ghi nhớ những sở thích khách muốn lưu cho lần mua sau, mà không làm chi phí lưu trữ và xử lý tăng theo toàn bộ lịch sử tin nhắn.

#### Hai cách cá nhân hóa hiện tại

![Hai luồng cá nhân hóa: tin nhắn và sở thích](docs/images/memory-flow.svg)

| Theo tin nhắn (ngắn hạn) | Theo sở thích (dài hạn) |
|---|---|
| Áp dụng cả khách vãng lai và thành viên. | Áp dụng tài khoản đã chủ động bật bộ nhớ. |
| Hiểu câu hỏi hiện tại và câu hỏi nối tiếp; ghi nhớ có giới hạn sản phẩm, chủ đề, ngân sách trong RAM. | Lưu ID sản phẩm yêu thích trong PostgreSQL; đăng nhập lại vẫn còn. |
| Ví dụ: hỏi tìm nước dưới 20.000đ, rồi hỏi “Món đó còn hàng không?”. | Ví dụ: lưu trà ô long, sau đó bấm gợi ý theo sở thích với ngân sách 30.000đ. |
| Hết hạn sau 30 phút không hoạt động, giới hạn 256 phiên; đổi phiên đăng nhập sẽ tách ngữ cảnh. | Tối đa 20 sở thích, đọc 5 mục gần đây, trả tối đa 5 gợi ý. Khách có quyền xóa hoặc tắt. |

Hiện hai luồng hoạt động riêng: ô chat hiểu yêu cầu và ngữ cảnh phiên; nút gợi ý cá nhân sử dụng sở thích đã lưu. **Chưa tự học hoặc ghi nhớ nhu cầu từ tin nhắn qua các phiên, chưa kết hợp bộ nhớ dài hạn vào mọi câu chat.**

#### Bài toán mở rộng: càng nhiều khách, bộ nhớ càng lớn

Nếu vector hóa mọi tin nhắn của từng khách, dung lượng, chi phí tạo vector và thời gian truy xuất sẽ tăng theo số lượt hội thoại. Giải pháp là dùng chung vector sản phẩm và chỉ lưu những liên kết cần thiết cho từng tài khoản.

![Nhiều tài khoản dùng chung kho vector sản phẩm](docs/images/memory-shared-vectors.svg)

Sản phẩm được biểu diễn bằng một vector 384 chiều do E5 ONNX tạo từ tên, thương hiệu, danh mục và quy cách. PostgreSQL lưu vector dùng chung dạng `real[]`; NumPy tính độ gần nghĩa. Mỗi tài khoản chỉ lưu liên kết tới sản phẩm mình đã chọn. Giá và tồn luôn đọc từ catalog hiện hành.

![So sánh dung lượng vector theo hai giả định](docs/images/memory-storage-comparison.svg)

*Biểu đồ 98% là ước tính lý thuyết khi giảm 500 xuống 10 vector mỗi người, không phải kết quả đo của hệ thống. Thiết kế thực tế còn tránh nhân bản vector catalog theo khách.*

| Giải pháp tối ưu | Lợi ích |
|---|---|
| RAM cache có thời hạn và giới hạn phiên | Giải phóng bộ nhớ khi khách không còn hoạt động. |
| Vector dùng chung, chống trùng liên kết | Không tạo lại vector sản phẩm cho mỗi khách hoặc mỗi lần lưu. |
| Tạo vector theo lô 16, so sánh hash trước khi cập nhật | Chỉ xử lý sản phẩm mới hoặc có nội dung thay đổi. |
| Chỉ đọc 5 sở thích gần đây, tối đa 1.000 ứng viên, trả 5 kết quả | Giới hạn công việc và lượng dữ liệu mỗi lượt. |
| Gợi ý cá nhân chạy local, không gọi LLM | Giảm chi phí gọi API và không cần encode mới khi gợi ý. |
| Quyền lưu tự nguyện, xác thực theo tài khoản | Hạn chế thu thập dữ liệu, không đọc sở thích của tài khoản khác. |

#### Kết quả đo và giới hạn

| LIVE · 15/12/2026 | Kết quả nghiệm thu |
|---|---:|
| Vector catalog dùng chung | **118/118** |
| Dung lượng bảng vector (gồm index và TOAST) | **288 KiB** |
| Tạo 118 vector sau khi nạp model | **4,254 giây** |
| Refresh khi catalog không đổi | **0,026 giây / 0 vector mới** |
| Gợi ý qua frontend proxy (5 lượt tuần tự) | **68–87 ms** |

![Biểu đồ P95 theo số request đồng thời](docs/images/memory-latency-benchmark.svg)

Ở 1.000 SKU, P95 với một request giảm từ 302,89 ms xuống 253,54 ms (**16,3%**) sau khi tối ưu truy vấn vector. Tuy nhiên, khi tăng đến 8 request đồng thời, P95 đạt 1.208,67 ms; throughput khoảng 6,7 request/giây. Đây là điểm cần đo lại nếu tải tăng. Chưa sử dụng pgvector hoặc Redis trên LIVE; chỉ bổ sung khi số đo cho thấy cần thiết.

Nguồn số liệu: [Nghiệm thu LIVE, benchmark TEST, CPU/RAM và cách đo](docs/PERSONALIZED_MEMORY.md). Dữ liệu nghiệp vụ LIVE phục vụ portfolio mô phỏng.

#### Hướng mở rộng: cá nhân hóa từ tin nhắn qua nhiều phiên

![Đề xuất bộ nhớ từ nội dung hội thoại](docs/images/memory-conversation-roadmap.svg)

Ngoài việc khách bấm lưu sản phẩm, hướng mở rộng là nhận diện sở thích hoặc ngân sách mua sắm mà khách nói rõ trong hội thoại, đề nghị khách xác nhận trước khi lưu, rồi lấy các mục phù hợp để hỗ trợ câu hỏi sau này. Ví dụ khách nói “Tôi thường mua trà ô long dưới 30.000đ” và đồng ý lưu; lần sau trợ lý có thể gợi ý theo thông tin đó. Nếu khách hỏi cà phê dưới 20.000đ, yêu cầu mới phải được ưu tiên.

Để tránh tốn tài nguyên, chỉ lưu dữ liệu đã tóm tắt và được đồng ý; ngân sách, danh mục, thương hiệu dùng SQL, chỉ dùng vector cho nội dung cần tìm theo nghĩa. Gộp thông tin trùng, giới hạn bộ nhớ và số mục truy xuất; không vector hóa toàn bộ chat, không lưu thông tin nhạy cảm hoặc suy đoán ngầm về khách. **Đây là hướng phát triển, chưa nằm trong bản LIVE hiện tại.**

#### Giao diện và minh chứng thực tế

<details>
<summary>Bộ nhớ phiên khách · PORTFOLIO · MÔ PHỎNG</summary>

![Khách hỏi tiếp về tồn của sản phẩm vừa tra trong cùng phiên](docs/images/25-guest-memory.webp)

</details>

<details>
<summary>Bật bộ nhớ cá nhân · PORTFOLIO · MÔ PHỎNG</summary>

![Tài khoản đăng nhập có thể chủ động bật bộ nhớ cá nhân](docs/images/26-personalized-memory.webp)

</details>

<details>
<summary>Gợi ý theo sở thích · PORTFOLIO · MÔ PHỎNG</summary>

![Gợi ý cá nhân hóa trong ngân sách 30.000 VND với giá và tồn từ catalog LIVE](docs/images/27-personalized-recommendation.webp)

</details>

<details>
<summary>Quản lý sở thích trên mobile · PORTFOLIO · MÔ PHỎNG</summary>

![Danh sách 20 sở thích cuộn riêng và ô nhập chat còn thấy trên mobile](docs/images/28-memory-management.webp)

</details>

<details>
<summary>Thông tin truy xuất · PORTFOLIO · MÔ PHỎNG</summary>

![Thông tin tra cứu hiển thị số sở thích đã đọc, NumPy và chế độ xử lý local](docs/images/29-memory-retrieval-evidence.webp)

</details>

### 4. Admin Copilot — trợ lý quản trị bằng AI

Thay vì phải mở nhiều trang để kiểm tra website hoặc theo dõi báo cáo, nhân viên có thể nhập yêu cầu như **"Thử xem trang mua sắm có hoạt động bình thường không?"**

Groq/Gemini giúp xác định yêu cầu thuộc nhóm công việc nào. Nhân viên xem đề xuất và xác nhận trước khi hệ thống thực hiện.

```mermaid
flowchart TD
    A["Nhân viên yêu cầu kiểm tra website"] --> B["LLM nhận diện công việc"]
    B --> C["Đề xuất kiểm thử website"]
    C --> D{"Nhân viên xác nhận?"}
    D -->|Không| E["Không thực thi"]
    D -->|Có| F["Worker nhận công việc"]
    F --> G["OpenClaw gọi công cụ kiểm thử"]
    G --> H["n8n điều phối"]
    H --> I["Playwright kiểm tra website"]
    I --> J["Trả kết quả cho Admin Copilot"]
```

![Admin Copilot thực thi Browser QA](docs/images/23-admin-copilot-browser-qa-result.webp)

*Lượt 14/12/2026 hiển thị định tuyến bằng Groq, OpenClaw Gateway và n8n Browser QA PASS. Các kiểm tra nhìn thấy trong ảnh đều PASS.*

<details>
<summary>Giao diện đề xuất và xác nhận tác vụ</summary>

![Giao diện Admin Copilot](docs/images/07-admin-copilot.webp)

</details>

### 5. OpenClaw — cầu nối từ yêu cầu AI đến công cụ

OpenClaw là thành phần thực sự gọi các công cụ đã được đăng ký trong dự án. Nó giúp kết nối yêu cầu của Admin Copilot với API hệ thống và quy trình n8n, thay vì để AI chỉ trả lời bằng văn bản.

| Thành phần | Vai trò |
|---|---|
| LLM Groq/Gemini | Hiểu yêu cầu và đề xuất công việc. |
| OpenClaw | Gọi đúng công cụ được phép để thực hiện công việc đã xác nhận. |
| n8n | Điều phối các bước cần thực hiện. |
| FastAPI / Playwright | Cung cấp dữ liệu và thực hiện chức năng hoặc kiểm thử cụ thể. |

Ví dụ, khi yêu cầu kiểm thử website được duyệt, worker Windows gọi công cụ OpenClaw `retailops_request_qa`. Công cụ gửi yêu cầu vào Master Workflow; n8n điều phối bài kiểm thử Playwright và trả bằng chứng về hệ thống.

![OpenClaw Gateway](docs/images/11-openclaw-gateway.webp)

*Gateway OpenClaw: tổng quan trạng thái kết nối và hoạt động.*

<details>
<summary>7 công cụ OpenClaw được tích hợp</summary>

| Công cụ | Nhiệm vụ |
|---|---|
| `retailops_health` | Kiểm tra frontend, API và database. |
| `retailops_n8n` | Kiểm tra khả năng sẵn sàng của n8n. |
| `retailops_reports` | Xem thông tin các báo cáo gần đây. |
| `retailops_request_qa` | Yêu cầu kiểm thử website theo phạm vi chỉ đọc. |
| `retailops_results` | Đọc kết quả QA và bằng chứng sự cố. |
| `retailops_copilot_reporting` | Yêu cầu n8n tạo ba báo cáo nháp. |
| `retailops_propose_incident` | Đề xuất xử lý sự cố để người quản lý xem xét. |

OpenClaw không có quyền chạy lệnh hệ thống tùy ý, truy vấn SQL tùy ý, tự sửa code, gửi Telegram trực tiếp hoặc tự triển khai phần mềm. Copilot V4 phân loại một tác vụ tại mỗi lượt, không phải AI tự lập và thực hiện kế hoạch nhiều bước.

Mã nguồn: [Plugin OpenClaw](openclaw/retailops/index.js) · [Admin Copilot V4](docs/ADMIN_COPILOT_V4.md).

</details>

### 6. n8n — tự động hóa công việc và báo cáo

n8n tập trung các bước xử lý vào một Master Workflow. Thay vì phải gọi từng chức năng riêng lẻ, hệ thống gửi yêu cầu đến workflow để đọc dữ liệu, tạo báo cáo hoặc điều phối kiểm thử.

![n8n Master Workflow](docs/images/09-n8n-master-workflow.webp)

*Canvas Master Workflow gồm các nhóm thu thập, kiểm tra dữ liệu, báo cáo, kiểm thử và gửi thông báo.*

| Nhóm công việc | Kết quả cung cấp cho quản lý |
|---|---|
| Sales Agent | Tổng hợp đơn hàng và giá trị theo khoảng thời gian. |
| Inventory Agent | Tổng hợp tồn kho, catalog và vấn đề cần xem xét. |
| AI Operations Agent | Theo dõi lượt thực thi AI và tình trạng vận hành. |
| System Health | Kiểm tra các dịch vụ có sẵn sàng hay không. |
| Browser QA | Kiểm tra các chức năng trên trình duyệt. |

![Agent Center](docs/images/19-agent-center.webp)

*Agent Center: chọn công việc, kỳ báo cáo và xem kết quả.*

![n8n reporting execution](docs/images/20-n8n-execution-reporting.webp)

*Execution #45 thành công trong 3,526 giây, tạo ba bản nháp báo cáo theo log nghiệm thu.*

Hệ thống cũng đã chuẩn bị bốn lịch: 08:00 báo cáo kho, 12:00 kiểm tra hệ thống, 18:00 báo cáo bán hàng và 21:00 báo cáo AI Operations. Các lịch chưa có đủ bằng chứng thực thi theo giờ; báo cáo theo lịch vẫn cần được duyệt trước khi gửi.

### 7. Phê duyệt báo cáo và gửi Telegram

```mermaid
flowchart LR
    A["Lấy số liệu"] --> B["Tạo báo cáo nháp"]
    B --> C{"Quản lý duyệt?"}
    C -->|Yêu cầu chỉnh sửa| B
    C -->|Đồng ý| D["Lưu yêu cầu gửi"]
    D --> E["n8n gửi Telegram"]
    E --> F["Ghi trạng thái gửi"]
```

Báo cáo được gắn với người duyệt, phiên bản nội dung và nơi nhận. Khi trạng thái gửi không rõ, hệ thống yêu cầu đối soát thay vì tự gửi lại liên tục. Đây là cách giữ con người trong vòng kiểm soát (human-in-the-loop).

![Approval Center](docs/images/17-approval-center.webp)

*Approval Center: theo dõi báo cáo đã duyệt và đã gửi.*

<p align="center"><img src="docs/images/21-telegram-delivery.webp" width="520" alt="Báo cáo quản trị nhận trên Telegram"></p>

*Minh chứng báo cáo Sales Agent được nhận trên Telegram sau phê duyệt. Nội dung ghi rõ phạm vi, nguồn và dữ liệu minh họa.*

### 8. Kiểm tra hệ thống và phát hiện lỗi website

Playwright mở trình duyệt và thực hiện các bước kiểm thử đã lập trình như tìm kiếm sản phẩm, thêm vào giỏ, kiểm tra đăng nhập/phân quyền và giao diện mobile. Kết quả giúp người quản lý và kỹ thuật biết khu vực nào hoạt động, khu vực nào lỗi hoặc chưa đủ điều kiện kiểm thử.

![System Monitoring](docs/images/15-system-monitoring.webp)

*Theo dõi trạng thái API, PostgreSQL, n8n và tích hợp hệ thống.*

![Browser QA](docs/images/14-browser-qa.webp)

*Kết quả kiểm thử đã lưu. Trạng thái BLOCKED có thể phản ánh phạm vi chưa được phép chạy, không đồng nghĩa website bị lỗi.*

![n8n execution 51](docs/images/24-n8n-execution-browser-qa.webp)

*Execution #51 ngày 14/12/2026 thành công trong 13,196 giây; minh chứng workflow được thực thi.*

## Khó khăn và cách giải quyết

Các vấn đề dưới đây xuất phát từ quá trình xây dựng và kiểm thử dự án, không phải tình huống giả định để minh họa.

| Khó khăn / lỗi gặp phải | Cách giải quyết | Kết quả hoặc bài học |
|---|---|---|
| Nhiều nguồn thiếu tên tiếng Việt, quy cách, ảnh hoặc giá; cùng mã có thông tin mâu thuẫn. | Kiểm tra mã vạch, đối chiếu đơn vị/quy cách, giữ nguồn và thời điểm. Dữ liệu thiếu hoặc mâu thuẫn được đánh dấu chờ kiểm tra. | Xây dựng catalog 118 SKU, có 98 giá tham chiếu được ghi nhận; không coi mọi sản phẩm đều đã đủ thông tin nguồn. |
| API thu thập trả 429 (quá giới hạn), một số nguồn trả 403 (từ chối truy cập). | Kiểm tra chính sách nguồn, giới hạn request và dừng khi bị từ chối; không tìm cách vượt chặn. Giữ dữ liệu đã xác minh và bổ sung từ nguồn phù hợp. | Tránh mất dữ liệu đã thu thập, hạn chế request thừa và không bịa thông tin còn thiếu. |
| Dữ liệu giá tham chiếu có thể khác giá bán, giá nhập và tồn kho. | Tách các loại giá; kiểm tra phiên bản và phê duyệt trước khi công bố. Sổ nhập xuất kho theo dõi số lượng và các khoản giữ hàng. | Cửa hàng và báo cáo có nguồn số liệu thống nhất; dữ liệu minh họa được phân loại riêng. |
| Chatbot có nguy cơ tư vấn sai giá hoặc sản phẩm không phù hợp. | Tìm theo từ khóa và ngữ nghĩa; lọc điều kiện, đọc lại giá/tồn từ database trước khi trả lời. | Có minh chứng truy vấn nước uống dưới 20.000 đồng trả sản phẩm và giá theo catalog. |
| Copilot hiểu nhầm từ "không" trong câu hỏi "có ... không?" là lệnh cấm, nên từ chối tác vụ kiểm thử hợp lệ. | Sửa nhận diện câu tiếng Việt, bổ sung kiểm thử câu hỏi và giới hạn quyền; dùng quy tắc dự phòng khi LLM lỗi. | Execution #47 ghi nhận Groq chọn đúng Browser QA; các lượt retest tiếp theo đạt phạm vi cho phép. |
| Provider LLM có giới hạn lượt gọi, từng có lỗi timeout hoặc phản hồi sai định dạng. | Giới hạn số request, kiểm tra định dạng phản hồi, phân loại lỗi và dùng phương án local/quy tắc phù hợp. | Trợ lý không phụ thuộc hoàn toàn vào một lần gọi AI; không nới hạn mức để ép chạy. |
| Browser QA ban đầu không kiểm tra được khu vực quản trị do thiếu thông tin đăng nhập phù hợp. | Dùng credential được mã hóa trên Windows cho tài khoản hiện có, khởi động lại worker đúng phiên và retest. | Từ 5 PASS và 4 BLOCKED lên 8/8 PASS trong phạm vi chỉ đọc, 0 FAIL; checkout ghi đơn vẫn ngoài phạm vi. |
| Docker Desktop thiếu dung lượng, từng không phù hợp để chạy thêm môi trường OpenClaw. | Dùng OpenClaw native trên Windows, giữ một stack chính, tận dụng model ONNX chạy CPU và tài nguyên đã có. | Không cần duy trì thêm môi trường Docker cho Gateway hoặc vector database riêng. |
| Gửi báo cáo có thể bị trùng nếu thử lại khi chưa rõ kết quả. | Gắn phê duyệt với phiên bản, nội dung và đích; lưu hàng đợi cùng trạng thái gửi, không tự gửi lại khi chưa đối soát. | Có minh chứng nhận báo cáo Telegram và trạng thái Đã gửi trên Approval Center. |

Chi tiết quá trình xử lý lỗi và kiểm thử: [Progress](docs/PROGRESS.md) · [Release V4](docs/RELEASE_V4.md).

## Kết quả đạt được

Dự án tích hợp được chuỗi công việc từ thu thập dữ liệu đến ứng dụng bán hàng, AI tư vấn, trợ lý quản trị, tự động hóa báo cáo và kiểm thử website.

| Hạng mục | Kết quả đã ghi nhận |
|---|---|
| Data Engineering | Xây dựng catalog 118 SKU với nguồn thông tin và các bước kiểm tra. |
| AI Shopping | Tư vấn sản phẩm dựa trên catalog và điều kiện người dùng. |
| Admin Copilot | Groq nhận diện yêu cầu kiểm tra website; OpenClaw và n8n thực thi có kiểm soát. |
| Reporting | Execution #45 tạo ba báo cáo nháp. |
| Delivery | Approval Center ghi Đã gửi; có ảnh báo cáo nhận trên Telegram. |
| Python | **31/31 PASS** trong nhóm kiểm thử mục tiêu V4. |
| Node.js | **9/9 PASS** kiểm tra hợp đồng công cụ và workflow. |
| TypeScript | **PASS** kiểm tra kiểu dữ liệu frontend. |
| Browser QA | **8/8 PASS** trong phạm vi chỉ đọc tại execution #48; **0 FAIL**. |
| Checkout COD | BLOCKED theo chính sách không tạo đơn trong lượt QA chỉ đọc. |
| Kiểm thử lại 14/12 | Copilot hiển thị Groq và Browser QA PASS; n8n execution #51 thành công. |

Kết quả được ghi từ log kiểm thử của chủ dự án ngày 12/12/2026 và ảnh minh chứng ngày 13–14/12/2026. [Chi tiết nghiệm thu](docs/RELEASE_V4.md).

## Công nghệ sử dụng

| Công nghệ | Mục đích |
|---|---|
| Python, SQL, HTTPX, openpyxl | Thu thập, xử lý và chuẩn hóa dữ liệu. |
| PostgreSQL, psycopg | Lưu trữ và truy vấn dữ liệu nghiệp vụ. |
| FastAPI, Pydantic | Xây dựng API và kiểm tra dữ liệu. |
| NumPy, scikit-learn | Tính toán, phân tích và các chức năng dự báo/phân nhóm. |
| E5, ONNX Runtime | Tìm kiếm sản phẩm theo ý nghĩa trên CPU. |
| Groq, Gemini | Mô hình ngôn ngữ hỗ trợ AI. |
| OpenClaw | Gọi công cụ hệ thống theo phạm vi cho phép. |
| n8n | Điều phối các quy trình tự động. |
| React, TypeScript, Vite, Tailwind CSS, ECharts | Giao diện và biểu đồ quản trị. |
| Playwright, pytest, Node.js tests | Kiểm thử tự động. |
| Docker Compose, GitHub Actions | Quản lý môi trường chạy và hỗ trợ kiểm thử. |

## Hướng dẫn chạy dự án

### 1. Chạy trên máy đã cấu hình

Trong thư mục dự án Windows, mở Docker Desktop nếu chưa chạy, sau đó dùng các launcher cá nhân hiện có:

```powershell
.\start.ps1
.\status.ps1
```

Khi muốn dừng:

```powershell
.\stop.ps1
```

Ba launcher trên được giữ riêng ở máy chủ dự án, không nằm trong repository. Máy mới sử dụng các bước bên dưới.

### 2. Cài đặt trên máy mới

Yêu cầu Windows/PowerShell, Docker Desktop, Python 3.12 và Node.js/npm tương thích với các phiên bản đã khóa trong repository.

```powershell
git clone https://github.com/taiiswibu/retailops-ai.git
Set-Location retailops-ai
git switch feature/live-only

if (-not (Test-Path .env)) { Copy-Item .env.example .env }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix frontend
npm.cmd ci --prefix qa
```

Cấu hình `.env` theo file mẫu trước khi chạy: mật khẩu PostgreSQL, khóa mã hóa n8n, credential nội bộ và các provider AI tùy chọn. Không đưa mật khẩu, API key, token hoặc file `.env` lên GitHub. Không ghi đè cấu hình hay dữ liệu đã có.

### 3. Khởi động cơ sở dữ liệu, backend và n8n

Trước khi build, đặt revision để worker có thể đối chiếu đúng phiên bản. Nếu cần tìm kiếm ngữ nghĩa, chuẩn bị model theo [Shopping V3](docs/SHOPPING_COPILOT_V3.md), đặt `RETAILOPS_RAG_ONNX=1` và `RETAILOPS_RAG_MODEL_DIR=/app/data/processed/models/e5-small` trong môi trường Compose trước khi build. Nếu chưa có model, hệ thống dùng tìm kiếm từ khóa.

```powershell
$env:RETAILOPS_REVISION = (git rev-parse HEAD).Trim()
docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml up -d --build --wait db automation-api n8n
```

API khởi tạo các bảng theo migrations. Với database mới, tạo tài khoản quản trị theo [Staff Authentication](docs/STAFF_AUTHENTICATION.md); catalog và dữ liệu vận hành cần được nhập/thu thập theo tài liệu [Catalog Quality](docs/CATALOG_QUALITY.md).

### 4. Chạy frontend

Mở terminal riêng tại thư mục dự án:

```powershell
npm.cmd run build --prefix frontend
npm.cmd run preview --prefix frontend
```

### 5. Bật chức năng AI và tự động hóa

Website và database không yêu cầu tất cả chức năng AI phải được cấu hình. Để dùng Copilot và Browser QA trên máy mới:

- Cấu hình các biến `RETAILOPS_REPORTING_*`, `RETAILOPS_SHOPPING_*` theo nhu cầu và điều kiện sử dụng provider; bật `RETAILOPS_COPILOT_LLM_ENABLED=1` khi reporting provider đã sẵn sàng.
- Thiết lập n8n Master từ [định nghĩa workflow](workflows/MASTER.json), credential nội bộ và webhook theo [runbook V4](docs/RELEASE_V4.md); không tự bật các lịch chưa được duyệt.
- Chuẩn bị OpenClaw bằng script có sẵn. Chỉ cài khi máy chưa có runtime:

```powershell
.\scripts\openclaw.ps1 -Action install -Root (Get-Location).Path
.\scripts\openclaw.ps1 -Action start -Root (Get-Location).Path
.\scripts\openclaw.ps1 -Action status -Root (Get-Location).Path
```

- Trong terminal riêng, khi API, Master, Gateway, token operations và credential QA hợp lệ đã sẵn sàng, chạy worker:

```powershell
.\.venv\Scripts\python.exe -u -m retailops.qa_worker
```

API revision phải khớp Git HEAD để Browser QA chạy. Hybrid RAG cần cài ONNX Runtime và chuẩn bị model/tokenizer local theo [hướng dẫn Shopping V3](docs/SHOPPING_COPILOT_V3.md). Telegram mặc định mock; chỉ cấu hình gửi thật đến nơi nhận đã duyệt. Clone mới không tự có dữ liệu, tài khoản, model hoặc credential của máy hiện tại.

### 6. Truy cập hệ thống

| Thành phần | Địa chỉ |
|---|---|
| Cửa hàng | http://127.0.0.1:4173/#/store |
| Quản trị | http://127.0.0.1:4173/#/admin |
| Admin Copilot | http://127.0.0.1:4173/#/admin/copilot |
| API / Swagger | http://127.0.0.1:8000/docs |
| PostgreSQL | `127.0.0.1:55432` |
| n8n | http://127.0.0.1:5678 |
| OpenClaw | http://127.0.0.1:18789/readyz |

### 7. Dừng hệ thống trên máy mới

Dùng Ctrl+C ở terminal frontend và worker, sau đó:

```powershell
.\scripts\openclaw.ps1 -Action stop -Root (Get-Location).Path
docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml stop
```

Các lệnh stop giữ dữ liệu và volume.

<details>
<summary>Cấu trúc mã nguồn</summary>

```text
retailops/          Backend, thu thập dữ liệu, nghiệp vụ và AI
frontend/           Website và trang quản trị
sql/                Định nghĩa bảng và migrations PostgreSQL
workflows/          n8n Master
openclaw/           Plugin và công cụ giới hạn
scripts/            Các chương trình hỗ trợ thu thập và vận hành
qa/                 Browser QA và kiểm thử Node.js
tests/              Kiểm thử Python
docs/               Tài liệu kỹ thuật và hình ảnh minh chứng
compose*.yaml       Cấu hình dịch vụ
```

</details>

## Phạm vi và giới hạn

- Dữ liệu sản phẩm tự thu thập được phân biệt với giá giả định, tồn kho và giao dịch dùng để minh họa nghiệp vụ. Dự án không thực hiện thanh toán hay giao hàng thương mại.
- Hệ thống chạy local; provider bên ngoài và máy chạy ảnh hưởng khả năng phục vụ. Có phân quyền, giới hạn tác vụ AI và phê duyệt báo cáo.
- Chưa nghiệm thu đầy đủ lịch tự động theo giờ, đối chiếu message ID/outbox Telegram độc lập, Gemini fallback thực tế của Copilot V4 và toàn bộ bộ kiểm thử PostgreSQL V4.
- Chưa đo ROI, năng suất thực tế tại doanh nghiệp hoặc chứng nhận triển khai production.

**Tác giả:** Vỏ Văn Tài — Data Engineering & AI Engineering  
[GitHub](https://github.com/taiiswibu) · [License](LICENSE)
