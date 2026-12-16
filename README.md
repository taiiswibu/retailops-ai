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
    D <--> F["Trợ lý mua sắm AI<br/>Phiên RAM, sở thích đã xác nhận"]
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

Checkpoint catalog từ các nguồn công khai, đối chiếu lại trên LIVE ngày 15/12/2026.

| Chỉ số | Kết quả |
|---|---:|
| Danh mục sản phẩm xây dựng | **118 SKU** |
| Sản phẩm có giá tham chiếu được ghi nhận | **98/118** |
| Sản phẩm có quy cách | **99/118** |
| Sản phẩm có hình ảnh | **102/118** |
| Sản phẩm có tên tiếng Việt | **115/118** |
| Sản phẩm có thương hiệu | **116/118** |
| Sản phẩm có danh mục | **113/118** |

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

**Bài toán:** Khi catalog có nhiều sản phẩm, khách hàng không phải lúc nào cũng biết chính xác tên, thương hiệu hoặc từ khóa để tìm kiếm. Một chatbot chỉ dựa vào mô hình ngôn ngữ cũng có thể đưa ra sản phẩm, giá hoặc thông tin tồn kho không đúng với cửa hàng.

**Giải pháp:** Xây dựng trợ lý mua sắm kết nối trực tiếp với catalog do hệ thống thu thập và quản lý. Khách hỏi bằng tiếng Việt, trợ lý hiểu nhu cầu, truy xuất sản phẩm phù hợp và trả lời dựa trên dữ liệu hiện hành thay vì để AI tự tạo thông tin.

| Yêu cầu của khách hàng | Cách hệ thống xử lý |
|---|---|
| “Tea+ giá bao nhiêu?” | Tra tên, thương hiệu hoặc mã sản phẩm; đọc giá hiện tại. |
| “Tìm nước uống dưới 20.000đ” | Xác định nhóm đồ uống, giới hạn ngân sách và tìm sản phẩm phù hợp. |
| “Món đó còn hàng không?” | Sử dụng ngữ cảnh của câu hỏi trước và kiểm tra lại tồn khả dụng. |
| “Tôi thường mua trà ô long dưới 30.000đ, hãy nhớ” | Đề xuất lưu thông tin mua sắm nếu tài khoản đã bật bộ nhớ; chỉ lưu khi khách xác nhận. |

#### Kiến trúc xử lý yêu cầu

```mermaid
flowchart TD
    A["Tin nhắn tiếng Việt"] --> B["FastAPI: hiểu yêu cầu và ngữ cảnh"]
    B --> C{"Loại yêu cầu"}
    C -->|Tra cứu đơn giản| D["SQL và quy tắc nghiệp vụ"]
    C -->|Tìm kiếm theo nhu cầu| E["Hybrid RAG"]
    C -->|Ghi nhớ hoặc gợi ý cá nhân| F["Bộ nhớ tài khoản và xử lý local"]
    E --> G["Từ khóa + ngữ nghĩa"]
    D --> H["Dữ liệu catalog hiện hành"]
    G --> H
    F --> H
    H --> I["Kiểm tra điều kiện giá, tồn và quyền"]
    I --> J["Phản hồi và thẻ sản phẩm phù hợp"]
```

Sơ đồ thể hiện các đường xử lý theo loại yêu cầu, không phải mọi câu hỏi đều chạy qua mô hình ngôn ngữ hoặc Hybrid RAG. Các câu hỏi về đơn hàng và chính sách có đường nghiệp vụ riêng, kiểm tra quyền trước khi trả lời.

#### Vì sao sử dụng Hybrid RAG?

Hybrid RAG (Retrieval-Augmented Generation) kết hợp hai cách tìm thông tin trước khi tạo câu trả lời:

- **Tìm theo từ khóa:** phù hợp với tên chính xác, thương hiệu và SKU.
- **Tìm theo ngữ nghĩa:** tìm những sản phẩm có nội dung gần với ý định của khách, ngay cả khi cách diễn đạt khác tên trong catalog.
- **Kết hợp kết quả:** hợp nhất thứ hạng bằng RRF (Reciprocal Rank Fusion), thay vì phụ thuộc duy nhất vào một phương pháp.

Hệ thống lấy ứng viên từ catalog theo điều kiện phù hợp, xếp hạng rồi trả các sản phẩm liên quan. Giá, tồn và quyền nghiệp vụ do backend kiểm soát; vector chỉ biểu diễn nội dung sản phẩm, không phải nguồn xác nhận giá hoặc tồn. Khi mô hình ngữ nghĩa không khả dụng, hệ thống có thể quay về tìm từ khóa.

<p align="center"><img src="docs/images/22-shopping-assistant-rag.webp" width="520" alt="Shopping Assistant tư vấn nước uống theo ngân sách"></p>

*Minh chứng giao diện trả sản phẩm theo ngân sách. Ảnh này xác nhận kết quả tư vấn, không xác nhận riêng phương pháp truy xuất hoặc provider của lượt hỏi.*

<details>
<summary><b>Chi tiết kỹ thuật — mô hình, truy xuất và giới hạn tài nguyên</b></summary>

| Thành phần | Quyết định thiết kế |
|---|---|
| Embedding | multilingual-e5-small, 384 chiều Float32; chuẩn hóa vector để tính cosine. |
| Inference | ONNX Runtime trên CPU, tokenizer giới hạn 128 token, cấu hình 2 intra-op và 1 inter-op thread. |
| Hybrid Retrieval | Cosine similarity, ngưỡng mặc định 0,80; RRF với k=60; tối đa 5 kết quả ở đường HybridIndex. |
| Cache | Vector tài liệu theo hash metadata, giới hạn 1.000 mục; cache vector truy vấn tối đa 256 mục, TTL 300 giây. |
| LLM | Groq/Gemini theo cấu hình; local fast path và quy tắc nghiệp vụ xử lý yêu cầu phù hợp mà không cần gọi LLM. |
| Nguồn dữ liệu | PostgreSQL là nguồn giá, tồn và catalog; không cache giá hoặc đơn hàng trong chỉ mục vector. |

Các giới hạn trên thuộc lớp truy xuất Hybrid RAG hiện có. Đường gợi ý cá nhân sử dụng bảng vector catalog lưu bền vững trong PostgreSQL, được trình bày riêng ở mục 3.1.

![Giao diện Shopping Assistant](docs/images/03-shopping-assistant.webp)

Mã nguồn: [Shopping retrieval](retailops/store/shopping_retrieval.py) · [Shopping agent](retailops/store/shopping_agent.py) · [Tài liệu AI Shopping](docs/SHOPPING_COPILOT_V3.md).

</details>

### 3.1. Cá nhân hóa trợ lý và tối ưu bộ nhớ

#### Bài toán thiết kế

Trợ lý cần hiểu cả **nhu cầu hiện tại** và **sở thích khách đã đồng ý lưu từ trước**. Tuy nhiên, nếu lưu toàn bộ tin nhắn hoặc xây dựng một kho vector riêng cho mỗi tài khoản, chi phí lưu trữ và xử lý sẽ tăng theo số khách hàng lẫn số lượt hội thoại.

Mục tiêu của kiến trúc là cá nhân hóa có chọn lọc, kiểm soát lượng dữ liệu mỗi request và tận dụng hạ tầng PostgreSQL/CPU hiện có.

#### Giải pháp 1 — Tách bộ nhớ ngắn hạn và dài hạn

![Kiến trúc hai tầng bộ nhớ](docs/images/memory-flow.svg)

| | Bộ nhớ ngắn hạn | Bộ nhớ dài hạn |
|---|---|---|
| Đối tượng | Khách vãng lai và thành viên | Thành viên đã bật bộ nhớ |
| Nơi lưu | RAM Cache | PostgreSQL |
| Nội dung | Sản phẩm vừa tra, chủ đề, ngân sách và ngữ cảnh cần thiết | Sản phẩm yêu thích, sở thích từ hội thoại và ngân sách đã xác nhận |
| Giới hạn | 256 phiên, hết hạn sau 30 phút không hoạt động | 20 sản phẩm yêu thích + 20 mục từ hội thoại mỗi tài khoản |
| Truy xuất | Theo phiên hiện tại | Theo tài khoản đã xác thực, chọn số mục cần thiết |

Không cần tải lại toàn bộ lịch sử để trả lời mỗi câu hỏi. Phiên đăng nhập thay đổi thì ngữ cảnh RAM được tách riêng; bộ nhớ dài hạn vẫn tồn tại cho chính tài khoản đó.

#### Giải pháp 2 — Cá nhân hóa từ sản phẩm yêu thích và tin nhắn

![Luồng ghi nhớ từ hội thoại qua nhiều phiên](docs/images/memory-conversation-roadmap.svg)

Bộ nhớ dài hạn có hai nguồn. Khách có thể chọn lưu sản phẩm yêu thích, hoặc nói rõ nhu cầu thường dùng trong hội thoại. Với tin nhắn, hệ thống nhận diện theo quy tắc tiếng Việt, đối chiếu danh mục, thương hiệu hoặc SKU trong catalog, tạo đề xuất và chỉ lưu sau khi khách xác nhận.

**Kịch bản đã nghiệm thu trên LIVE:**

| Bước | Khách hàng | Hệ thống |
|---|---|---|
| 1. Ghi nhớ | “Tôi thường mua trà ô long dưới 30.000đ, hãy nhớ.” | Đề xuất thông tin cần lưu; khách xác nhận. |
| 2. Quay lại | Đăng nhập lại và hỏi “Gợi ý đồ uống.” | Dùng sở thích đã lưu, trả 3 SKU ô long còn hàng trong khoảng 10.600–17.600đ tại checkpoint. |
| 3. Đổi nhu cầu | “Tìm cà phê dưới 20.000đ.” | Ưu tiên cà phê và ngân sách mới; trả rỗng nếu không có sản phẩm phù hợp, không ép gợi ý trà. |

![Gợi ý theo sở thích hội thoại sau khi đăng nhập lại](docs/images/31-conversation-recall.webp)

**Nguyên tắc:** sở thích cũ là thông tin hỗ trợ, không thay thế yêu cầu hiện tại. Bộ nhớ không tự học từ mọi tin nhắn, không lưu toàn bộ chat hoặc suy diễn thông tin nhạy cảm. Quy tắc nhận diện hiện có phạm vi hữu hạn; chưa phải một hệ thống học hành vi tự động.

#### Giải pháp 3 — Một kho vector sản phẩm dùng chung

![Nhiều tài khoản dùng chung kho vector sản phẩm](docs/images/memory-shared-vectors.svg)

Thay vì tạo embedding riêng cho từng tài khoản, mỗi SKU có một vector dùng chung. Sở thích sản phẩm chỉ lưu liên kết đến SKU; sở thích hội thoại được biểu diễn bằng dữ liệu có cấu trúc (định danh catalog và giới hạn ngân sách), không cần vector hóa.

Vì vậy, số vector sản phẩm tăng theo quy mô catalog, không tăng theo số tài khoản. Lượng dữ liệu cá nhân vẫn tăng theo số khách bật bộ nhớ nhưng được giới hạn theo số mục mỗi tài khoản.

<details>
<summary><b>Minh họa quy mô: 10.000 người dùng</b></summary>

![So sánh dung lượng vector theo giả định thiết kế](docs/images/memory-storage-comparison.svg)

Một vector Float32 384 chiều cần 1.536 byte dữ liệu thô. Với 10.000 khách, nếu lưu 500 vector tin nhắn mỗi người thì cần 7,68 GB; nếu chỉ lưu 10 vector hữu ích mỗi người thì còn 153,6 MB, giảm 98%.

Đây là **giả định lý thuyết** để giải thích vì sao phải giới hạn bộ nhớ, không phải số đo tiết kiệm thực tế. Kiến trúc đang chạy không cần vector riêng cho từng sở thích: 118 vector catalog dùng chung chiếm 288 KiB trên PostgreSQL tại checkpoint LIVE (gồm index và TOAST, không gồm bảng liên kết tài khoản hay toàn bộ database).

</details>

#### Giải pháp 4 — Giới hạn chi phí mỗi yêu cầu

| Vấn đề | Cách tối ưu đã triển khai |
|---|---|
| Hội thoại dài làm tăng RAM và dữ liệu lưu | TTL/LRU cho phiên; chỉ ghi mục mua sắm rõ ràng đã xác nhận, gộp mục trùng. |
| Tìm lại quá nhiều thông tin cá nhân | Gợi ý hội thoại dùng tối đa 3 sở thích phù hợp và 1 ngân sách; đường sản phẩm yêu thích đọc 5 mục gần đây, tối đa 1.000 ứng viên và trả 5 kết quả. |
| Tạo embedding lặp lại | Refresh theo hash nội dung và mã model, chỉ tạo vector mới hoặc đã thay đổi; batch tối đa 16 mục. |
| Chi phí inference và API LLM | Hai đường gợi ý cá nhân xử lý local; dùng SQL và NumPy, không encode mới hoặc gọi LLM khi gợi ý. |
| Dữ liệu catalog thay đổi | Loại vector sai hash/model; giá và tồn đọc từ SQL, fallback về metadata hoặc đường chat thông thường khi cần. |
| Truy cập bộ nhớ trái phép | Xác thực theo phiên tài khoản, xác nhận ghi, khóa giao dịch khi thêm mục; hỗ trợ từ chối, xóa từng mục, xóa tất cả hoặc tắt bộ nhớ. |

**Kết quả LIVE ngày 15/12/2026:** 118/118 vector catalog, bảng vector 288 KiB. Refresh đầu tiên mất 4,254 giây sau khi nạp E5; lần refresh lại chỉ mất 0,026 giây và cập nhật 0 vector khi metadata không thay đổi.

#### Giải pháp 5 — Tối ưu đường truy xuất vector bằng profiling

Sau khi giới hạn dữ liệu, vấn đề tiếp theo là độ trễ khi nhiều yêu cầu đến đồng thời. Profiling cho thấy một phần đáng kể thời gian nằm ở việc chuyển và giải mã mảng vector từ PostgreSQL sang Python, không chỉ ở phép tính cosine.

**Trước tối ưu:** đọc mảng PostgreSQL theo đường thông thường, chuyển sang NumPy và tính điểm cho từng ứng viên.

**Sau tối ưu:** lọc embedding theo hash/model tại PostgreSQL, truyền mảng bằng định dạng nhị phân với `array_send`, đọc bằng `np.frombuffer`, chuẩn hóa cả ma trận và tính cosine theo lô bằng `np.einsum`. Vẫn giữ nguyên tập ứng viên và công thức xếp hạng; không thêm dịch vụ hoặc cache mới chỉ để tăng tốc.

| Công đoạn (profile 1.000 SKU, trung vị 5 lượt) | Trước | Sau |
|---|---:|---:|
| Truy vấn vector và truyền kết quả | 60,40 ms | 51,81 ms |
| Giải mã kết quả trong Python | 44,45 ms | 2,23 ms |
| Phần còn lại, gồm hash và cosine | 28,74 ms | 12,08 ms |
| **Tổng đường tính điểm** | **137,22 ms** | **66,16 ms** |

Tổng đường tính điểm giảm khoảng **51,8%**; riêng bước giải mã vector giảm khoảng **95,0%**. Đây là kết quả profiling các công đoạn, khác với độ trễ của toàn API.

#### Hiệu năng trước và sau tối ưu

![Tổng quan giảm độ trễ và tăng thông lượng](docs/images/memory-performance-summary.svg)

![So sánh P50 và P95 trước và sau tối ưu](docs/images/memory-latency-benchmark.svg)

| Tải đồng thời | P50 trước → sau | P95 trước → sau | Request/giây trước → sau |
|---|---:|---:|---:|
| 1 request | 205,52 → 133,56 ms | 245,67 → 163,91 ms | 4,84 → 7,37 |
| 8 request | 877,56 → 494,99 ms | 1.114,76 → 563,16 ms | 7,12 → 14,83 |

P50 là trung vị thời gian phản hồi; P95 là ngưỡng thời gian mà khoảng 95% lượt đo không vượt quá. Throughput là số request hệ thống xử lý mỗi giây.

**Kết quả:** ở 8 request đồng thời, độ trễ P95 giảm 49,5% và throughput tăng 108,3%. Hai phiên bản trả cùng thứ tự năm sản phẩm trong bộ đo; cả hai có 0 lượt gọi LLM hoặc encode mới. Không đánh đổi kết quả truy xuất trong phạm vi fixture đã kiểm tra.

*Điều kiện benchmark A/B:* cùng 1.000 SKU tổng hợp, 8 tài khoản, cùng vector 384 chiều, 24 request đo và 2 lượt làm nóng mỗi cấu hình, cùng máy Windows và PostgreSQL 16.16. Đo qua ASGI, gồm xác thực, kết nối, truy vấn, xếp hạng và JSON; không gồm độ trễ trình duyệt hoặc mạng thật. Đây là benchmark ngắn của đường gợi ý từ sản phẩm yêu thích, không phải số đo chung cho mọi câu chat hoặc SLA production.

#### Quyết định kiến trúc và khả năng mở rộng

Hiện sử dụng PostgreSQL `real[]` và NumPy thay vì thêm vector database độc lập. Với 118 SKU trên LIVE và phạm vi benchmark đã đo, lựa chọn này giảm số dịch vụ phải vận hành, đồng thời cho phép tối ưu ngay điểm nghẽn trong đường truy xuất hiện hữu.

Khi catalog hoặc lưu lượng tăng, cần đo lại P95, throughput, CPU/RAM, chi phí truyền vector, độ bao phủ ứng viên và chất lượng gợi ý. Chỉ đánh giá pgvector, index gần đúng, cache phân tán hoặc connection pooling khi số đo chỉ ra nhu cầu. Chưa triển khai pgvector/Redis trên LIVE; chưa chứng minh khả năng phục vụ hàng nghìn khách đồng thời hoặc chất lượng cá nhân hóa trên tập khách hàng thật.

#### Minh chứng và tài liệu kỹ thuật

<details>
<summary><b>Ảnh giao diện và kịch bản nghiệm thu</b></summary>

![Bộ nhớ phiên khách](docs/images/25-guest-memory.webp)

![Bật bộ nhớ cá nhân](docs/images/26-personalized-memory.webp)

![Gợi ý từ sản phẩm yêu thích](docs/images/27-personalized-recommendation.webp)

![Quản lý sở thích trên mobile](docs/images/28-memory-management.webp)

![Thông tin truy xuất tại checkpoint sản phẩm yêu thích](docs/images/29-memory-retrieval-evidence.webp)

![Xác nhận lưu từ hội thoại](docs/images/30-conversation-confirm.webp)

![Quản lý bộ nhớ hội thoại trên mobile](docs/images/32-conversation-mobile.webp)

![Ưu tiên yêu cầu mới](docs/images/33-conversation-priority.webp)

</details>

**Nghiệm thu:** migration 020/021, kiểm tra ghi nhớ qua đăng nhập lại, từ chối lưu, xóa/tắt, cách ly tài khoản, giới hạn và ưu tiên yêu cầu mới. Backend 231 test PASS, frontend build PASS tại đợt phát hành Issue #30.

[Thiết kế bộ nhớ, benchmark chi tiết và rollback](docs/PERSONALIZED_MEMORY.md) · [Source Conversation Memory](retailops/store/conversation_memory.py) · [Source Shopping Memory](retailops/store/shopping_memory.py) · [Kết quả CI](https://github.com/taiiswibu/retailops-ai/actions/runs/49506679397).

### 3.2. Skill-based AI Agent — tự xây dựng 8 module nghiệp vụ

**Bài toán:** Nếu chỉ dùng một prompt chung cho mọi câu hỏi, trợ lý phải xử lý cùng lúc nhiều quy tắc không liên quan: tìm hàng, tư vấn, so sánh, ngân sách, giỏ hàng, đơn hàng và chính sách. Prompt trở nên khó bảo trì, model dễ chọn sai thao tác và lượng nội dung gửi đến LLM tăng.

**Giải pháp:** Tự xây dựng kiến trúc Skill-based Agent gồm 8 Skill chuyên biệt bằng Python. Mỗi Skill tách hướng dẫn nghiệp vụ (`SKILL.md`) khỏi mã xử lý (`tools.py`). Một Skill Registry quản lý lựa chọn Skill, giới hạn hướng dẫn nạp vào prompt và quyền sử dụng công cụ. Đây là lớp do dự án triển khai, không phải tám model AI riêng hoặc các plugin có sẵn của OpenClaw.

![Tám module Skill của Shopping Assistant](docs/images/shopping-skill-registry.svg)

#### Tám Skill tự xây dựng

| Skill | Chức năng | Ví dụ yêu cầu |
|---|---|---|
| [Conversation](retailops/store/shopping_skills/conversation/SKILL.md) | Giao tiếp, làm rõ nhu cầu, giữ ngữ cảnh và chuyển hướng câu ngoài phạm vi; không tra catalog chỉ để chào hỏi. | “Bạn hỗ trợ được những gì?” |
| [Product Advisor](retailops/store/shopping_skills/product_advisor/SKILL.md) | Tư vấn theo mục đích, nhóm hàng, ngân sách và điều kiện loại trừ. | “Gợi ý đồ ăn nhẹ để xem phim.” |
| [Product Search](retailops/store/shopping_skills/product_search/SKILL.md) | Tìm SKU, tên, thương hiệu, quy cách; tra giá và tồn hiện tại. | “Tea+ giá bao nhiêu?” |
| [Comparison](retailops/store/shopping_skills/comparison/SKILL.md) | So sánh sản phẩm theo giá, quy cách và tồn có căn cứ. | “So sánh Pepsi và 7Up.” |
| [Budget Planner](retailops/store/shopping_skills/budget_planner/SKILL.md) | Kiểm soát giới hạn giá, kế thừa ngân sách theo ngữ cảnh và ưu tiên ngân sách mới. | “Chỉ tìm món dưới 30.000đ.” |
| [Cart Assistant](retailops/store/shopping_skills/cart_assistant/SKILL.md) | Đề xuất sản phẩm và số lượng, hướng khách đến giỏ hàng để xác nhận. | “Tôi muốn mua hai chai này.” |
| [Order Support](retailops/store/shopping_skills/order_support/SKILL.md) | Tra cứu đơn của tài khoản đã xác thực, không đưa dữ liệu đơn riêng tư vào model. | “Cho tôi xem đơn của mình.” |
| [Store Policy](retailops/store/shopping_skills/store_policy/SKILL.md) | Tra chính sách giao nhận, thanh toán, đổi trả, quyền riêng tư và nguồn dữ liệu. | “Cửa hàng có chính sách đổi trả không?” |

Budget Planner hiện là Skill bổ trợ cho các nghiệp vụ mua sắm, không phải một tác vụ độc lập. Giới hạn giá chủ yếu áp dụng theo từng SKU; chưa triển khai bộ tối ưu tổng ngân sách của giỏ nhiều món. Cart Assistant không tự tạo đơn, thanh toán hoặc hủy đơn.

#### Cách Skill được lựa chọn và thực thi

```mermaid
flowchart TD
    A["Tin nhắn và ngữ cảnh phiên"] --> B["Backend định tuyến nghiệp vụ"]
    B --> C{"Quy tắc local đủ chắc chắn?"}
    C -->|Có| D["Thực hiện nghiệp vụ local"]
    C -->|Chưa đủ| E{"LLM được bật, câu hỏi phù hợp?"}
    E -->|Không| F["Tra cứu cơ bản hoặc hỏi rõ"]
    E -->|Có| G["Registry chọn tối đa 2 Skill"]
    G --> H["Nạp SKILL.md vào prompt lập kế hoạch"]
    H --> I["LLM trả plan_shopping theo schema"]
    I --> J["Backend kiểm tra plan và quyền tool"]
    D --> J
    J --> K["tools.py đọc catalog hoặc nghiệp vụ được phép"]
    K --> L{"Cần đánh giá lại và còn ngân sách model?"}
    L -->|Có| M["Chọn Skill theo tác vụ thực tế; review_shopping"]
    L -->|Không| N["Backend dựng phản hồi từ dữ liệu"]
    M --> N
    F --> N
    N --> O["Lưu intent, skills, tools và telemetry"]
```

Sơ đồ mô tả đường Shopping Agent thông thường. Các đường ghi nhớ hội thoại và gợi ý cá nhân local ở mục 3.1 có thể xử lý trực tiếp mà không cần nạp Skill vào LLM.

**Ví dụ:** Khách hỏi “Gợi ý đồ ăn nhẹ dưới 30.000đ”. Registry chọn `product_advisor` và `budget_planner` cho lượt lập kế hoạch nếu cần LLM. Khi thực thi, backend giữ nhóm hàng, lọc ngân sách và lấy sản phẩm từ catalog; có thể sử dụng Hybrid RAG khi phù hợp. Nếu câu hỏi đã đủ rõ để xử lý local thì không phải gọi model. Nếu cần lượt đánh giá kết quả, Registry chọn lại Skill theo hành động thực tế của plan, không giữ cứng dự đoán ban đầu.

![Chọn lọc Skill theo từng giai đoạn](docs/images/shopping-skill-loading.svg)

#### Tối ưu prompt, tài nguyên và quyền công cụ

| Vấn đề | Quyết định kỹ thuật đã triển khai |
|---|---|
| Prompt chứa nhiều hướng dẫn thừa | Selective Skill Loading: chỉ nạp tối đa 2 trong 8 Skill ở mỗi lần lập kế hoạch hoặc đánh giá. |
| Hướng dẫn dài hoặc sai cấu trúc | Giới hạn 1.200 ký tự nội dung mỗi Skill; kiểm tra metadata, đường dẫn cố định và kích thước file tối đa 4.096 byte. |
| Đọc file lặp lại | `lru_cache` lưu nội dung hướng dẫn đã đọc, giới hạn theo số Skill. |
| Model hiểu sai loại yêu cầu | Plan được kiểm tra schema Pydantic và tham chiếu đã quan sát; lượt review chọn Skill theo action của plan thực tế. |
| Gọi tool vượt quyền | Registry ánh xạ intent sang tập tool được phép; backend kiểm tra trước khi dispatch vào module Python cố định. Model không thể tự đăng ký tool hoặc chọn đường dẫn file. |
| Quá nhiều request model | Tối đa 2 lần gọi HTTP model mỗi lượt Shopping Agent, gồm cả plan, review và fallback; giới hạn 24 lượt/giờ và 6 lượt/phút trên mỗi tiến trình API. |
| Câu đơn giản không cần AI sinh | Ưu tiên local fast path; nếu thiếu hướng dẫn Skill, hết quota hoặc provider lỗi, dùng đường cơ bản/hỏi rõ thay vì cố gọi model. |
| Khó theo dõi hành vi Agent | Lưu `intent`, `skills`, `tools`, `attempts.skills_loaded`, provider, token và latency đo được trong `agent_runs`. |

![So sánh số module hướng dẫn được nạp](docs/images/shopping-skill-prompt-budget.svg)

Việc giới hạn 2/8 Skill nghĩa là giảm tối đa 75% **số module hướng dẫn** so với giả định luôn nạp cả tám. Đây là giới hạn thiết kế, không phải kết quả benchmark token, chi phí hay độ trễ. Chưa có phép đo A/B riêng cho selective loading; benchmark ở mục 3.1 đo đường gợi ý sản phẩm yêu thích, không phải mức tăng tốc do Skill.

#### Phân biệt Skill, Tool, RAG và Memory

| Thành phần | Trách nhiệm |
|---|---|
| Skill | Quy tắc nghiệp vụ: nên xử lý yêu cầu như thế nào. |
| Tool | Hành động cụ thể: đọc sản phẩm, kiểm tồn, so sánh, tra đơn hoặc chính sách. |
| LLM | Hiểu ngôn ngữ và đề xuất kế hoạch trong schema giới hạn. |
| Hybrid RAG | Truy xuất sản phẩm phù hợp theo từ khóa và ngữ nghĩa. |
| Conversation Memory | Cung cấp ngữ cảnh phiên và sở thích dài hạn đã được xác nhận. |
| FastAPI và PostgreSQL | Thực thi quy tắc, phân quyền, xác minh dữ liệu và lưu bằng chứng. |

**Kiểm thử:** bộ test Skill kiểm tra đủ tám module, lựa chọn đúng hướng dẫn theo intent, không nạp Skill ngoài phạm vi, kiểm tra quyền tool, thực thi module thật, đổi Skill giữa plan/review và fallback khi thiếu hướng dẫn. Provider được giả lập trong các test lựa chọn prompt; không coi đó là bằng chứng mọi Skill đều đã gọi LLM thật trên LIVE. Các đường tích hợp và lưu telemetry đã có trong source.

**Giá trị kiến trúc:** thêm nghiệp vụ mới theo module giúp dễ bảo trì, kiểm soát phạm vi prompt và quyền công cụ; không phải sửa một prompt lớn chứa toàn bộ nghiệp vụ. Khi bổ sung Skill cần cập nhật Registry, schema/tool allowlist, định tuyến và test tương ứng.

[Mã nguồn 8 Skill](retailops/store/shopping_skills) · [Skill Registry](retailops/store/shopping_skills/registry.py) · [Shopping Agent](retailops/store/shopping_agent.py) · [Shopping Engine](retailops/store/shopping.py) · [Skill Tests](tests/test_shopping_skills.py).

### 4. Admin Copilot — trợ lý quản trị bằng AI

**Bài toán:** Người quản lý phải mở nhiều màn hình để kiểm tra đơn hàng, kho, chất lượng catalog, tình trạng AI và các dịch vụ kỹ thuật. Khi có vấn đề, nhân viên còn phải tổng hợp số liệu, đối chiếu log và chuyển thông tin cho người phụ trách.

**Giải pháp:** Xây dựng Admin Copilot làm điểm tiếp nhận yêu cầu quản trị bằng tiếng Việt. Trợ lý hiểu loại công việc, đề xuất phạm vi, gọi công cụ có sẵn thông qua OpenClaw và n8n, sau đó hiển thị kết quả có nguồn và trạng thái. AI hỗ trợ điều phối; số liệu và nghiệp vụ vẫn do backend kiểm soát.

![Bốn nhóm công việc của Admin Copilot](docs/images/admin-copilot-capabilities.svg)

#### 4.1. Các chức năng hiện có

| Chức năng | Ví dụ yêu cầu | Kết quả cung cấp |
|---|---|---|
| Kiểm tra hệ thống | “Kiểm tra hệ thống giúp tôi” | Trạng thái OpenClaw, FastAPI, Storefront, PostgreSQL và n8n. |
| Tạo báo cáo quản trị | “Tạo báo cáo quản trị” | Ba bản nháp Sales, Admin/Inventory và AI Operations trong kỳ mặc định 30 ngày. |
| Kiểm thử website | “Thử xem trang mua sắm có hoạt động bình thường không?” | Kết quả Playwright theo từng chức năng, mã lượt QA và liên kết xem bằng chứng. |
| Xem lịch sử Agent | “Xem lịch sử Agent” | Metadata các lượt chạy gần đây: loại Agent, thời điểm và trạng thái xử lý. |
| Gửi báo cáo Telegram | “Gửi báo cáo Telegram” | Chuyển đến Approval Center để kiểm tra nội dung, phiên bản và nơi nhận; không tự gửi từ Copilot. |

Bốn hàng đầu là bốn tác vụ thực thi của Copilot (`health`, `reporting`, `qa`, `recent`). Gửi Telegram là luồng phê duyệt riêng được liên kết từ giao diện. Copilot hiện không phải chatbot phân tích SQL tự do, không hỗ trợ tự chọn kỳ báo cáo tùy ý hay tự thực hiện nhiều tác vụ trong một câu hỏi. Agent Center có luồng lập báo cáo với kỳ tùy chọn riêng.

![Giao diện Admin Copilot với các nhóm tác vụ và lịch sử](docs/images/07-admin-copilot.webp)

#### 4.2. Kiến trúc xử lý một yêu cầu

```mermaid
flowchart TD
    A["Yêu cầu tiếng Việt hoặc nút tác vụ"] --> B["FastAPI: kiểm tra quyền và phạm vi"]
    B --> C{"Cách chọn tác vụ"}
    C -->|Câu tự nhiên| D["LLM Groq/Gemini hoặc quy tắc dự phòng"]
    D --> E["Hiển thị đề xuất"]
    E --> F{"Nhân viên xác nhận?"}
    F -->|Hủy| X["Không thực thi"]
    F -->|Đồng ý| G["Lưu job vào PostgreSQL"]
    C -->|Nút tác vụ cố định| G
    G --> H["Worker Windows nhận job"]
    H --> I["OpenClaw gọi tool được phép"]
    I --> J{"Tác vụ"}
    J --> K["Health: đọc trạng thái dịch vụ"]
    J --> L["Reporting: n8n tạo ba báo cáo"]
    J --> M["QA: n8n và Playwright"]
    J --> N["Recent: đọc metadata Agent"]
    K --> O["Lưu kết quả và bằng chứng"]
    L --> O
    M --> O
    N --> O
    O --> P["Admin Copilot hiển thị kết quả"]
    L --> Q["Approval Center: duyệt báo cáo"]
    Q --> R["Delivery: Telegram nếu được cấu hình"]
```

**Phân chia trách nhiệm:**

| Thành phần | Vai trò kỹ thuật |
|---|---|
| LLM | Hiểu ý định từ câu tự nhiên, trả đúng một mã tác vụ đã định nghĩa; không trực tiếp thực thi. |
| FastAPI | Xác thực staff, kiểm tra đề xuất, giới hạn số lượt, tạo và kiểm chứng kết quả job. |
| PostgreSQL | Lưu job, trạng thái, số liệu, phiên bản báo cáo và nhật ký. |
| Windows worker | Nhận job đang chờ và thực hiện đúng nhánh được cấp phép. |
| OpenClaw | Cầu nối gọi các công cụ đã đăng ký, không cho model truy cập shell/SQL tùy ý. |
| n8n | Điều phối quy trình báo cáo và Browser QA; không thay thế backend tính số liệu. |
| Playwright | Thực hiện kịch bản kiểm thử trình duyệt cố định. |

Ví dụ, khi người dùng yêu cầu tạo báo cáo, Copilot không để LLM tự viết truy vấn database. Model chỉ chọn tác vụ `reporting`. Sau khi xác nhận, backend ghi job, worker gọi OpenClaw, OpenClaw yêu cầu n8n chạy workflow báo cáo. Kết quả là ba báo cáo có ID và execution ID để truy vết.

#### 4.3. Báo cáo quản trị — từ dữ liệu đến quyết định

Một yêu cầu báo cáo của Copilot tạo đồng thời ba bản nháp trong kỳ 30 ngày, theo múi giờ Asia/Ho_Chi_Minh. Mỗi báo cáo có số liệu, nguồn, thời điểm lập, vấn đề cần chú ý, đề xuất hành động và bộ phận phụ trách.

![Ba nhóm báo cáo và vai trò của AI](docs/images/admin-copilot-reporting.svg)

**A. Sales Agent — báo cáo bán hàng và đối soát**

Mục tiêu là giúp quản lý biết nhóm đơn đang ở trạng thái nào, khoản tiền nào đã ghi nhận và vấn đề nào cần nhân viên xử lý.

| Nhóm chỉ số | Nội dung và cách tính |
|---|---|
| Đơn hàng | Đếm đơn tạo trong kỳ, đơn chờ xử lý, hủy, hết hạn; phân nhóm theo trạng thái và ngày tạo. |
| Tiền đã thu | Tổng số tiền và số chứng từ ghi nhận trong kỳ từ bảng payment receipts. |
| Tiền chưa thu | Tổng giá trị và phí đã chấp nhận của đơn chưa paid, còn hiệu lực; loại đơn hủy/hết hạn. Đơn chờ phí đếm riêng. |
| Sản phẩm bán chạy | Tối đa 5 SKU theo số lượng từ đơn completed, kèm giá trị dòng hàng. |
| Vấn đề ưu tiên | Đơn chờ, hủy, hết hạn, chưa thu, chờ phí hoặc chứng từ cần đối soát; kèm người phụ trách. |

**Nguồn:** `retail.orders`, `retail.order_items`, `retail.payment_receipts`.

Ví dụ, khi phát hiện chứng từ cần đối soát, báo cáo chỉ ra nhóm việc và đề nghị quản lý thu ngân kiểm tra chứng từ. AI không tự thu tiền, hoàn tiền hay suy đoán nguyên nhân hủy đơn. Tiền thu không đồng nghĩa doanh thu kế toán; trạng thái đơn là hiện trạng của nhóm đơn tạo trong kỳ, không phải ảnh chụp tại ngày quá khứ.

![Báo cáo đơn hàng và giá trị trên trang quản trị](docs/images/18-report-order-value.webp)

*Ảnh minh chứng màn hình phân tích nghiệp vụ liên quan; không phải toàn bộ nội dung bản nháp Sales Agent.*

**B. Admin Agent — báo cáo kho và chất lượng catalog**

Mục tiêu là giúp quản lý kho và catalog xác định sản phẩm thiếu thông tin, hàng không đủ bán, lô cần kiểm tra và hàng đợi nghiệp vụ.

| Nhóm chỉ số | Nội dung và cách xử lý |
|---|---|
| Chất lượng catalog | Tổng SKU, thiếu giá bán đã duyệt, thiếu ảnh, thiếu tên tiếng Việt. |
| Tồn kho | SKU có tồn, hết hàng đủ bán, dưới ngưỡng tối thiểu; tồn thực tế, giữ hàng và đủ bán theo đơn vị. |
| Hạn dùng | Lô hết hạn, cận hạn theo chính sách cấu hình và lô chưa ghi hạn dùng. |
| Hàng đợi | Đơn bán chờ xử lý và đơn nhập chưa hoàn tất tại thời điểm lập. |
| Ưu tiên xử lý | Liệt kê SKU/lô có vấn đề và đề xuất bộ phận kho, nhập hàng hoặc catalog kiểm tra. |

**Nguồn:** `retail.inventory_balances`, `retail.batches`, `retail.inventory_policy`, sản phẩm/revision/giá đã duyệt và đơn hàng.

Ví dụ, SKU có lượng đủ bán thấp hơn ngưỡng sẽ được đưa vào nhóm cần kiểm tra. Người quản lý đối chiếu nhu cầu và đơn mua trước khi quyết định nhập. Hệ thống không tự đặt hàng, giảm giá, xóa lô hay dự báo nhu cầu nhập từ một cảnh báo tồn.

![Quản lý tồn kho và lượng hàng khả dụng](docs/images/05-inventory-management.webp)

Kho và catalog là số liệu hiện trạng lúc lập báo cáo, không hồi tố theo kỳ 30 ngày. Không cộng các đơn vị khác nhau; lô thiếu hạn dùng không được mặc định là còn hạn. Admin Copilot tạo Admin report có thông tin kho, không gọi riêng workflow Inventory có nghiệp vụ xử lý giữ hàng hết hạn.

**C. AI Operations Agent — báo cáo vận hành AI và dữ liệu**

Mục tiêu là giúp kỹ thuật theo dõi AI có hoạt động ổn định không, điểm nào cần kiểm tra và pipeline dữ liệu có gặp lỗi hay không.

| Nhóm chỉ số | Nội dung và cách diễn giải |
|---|---|
| Lượt sử dụng | Tổng agent runs, lượt chatbot, lượt thất bại, đang chạy và lượt fallback đã ghi nhận. |
| Hiệu năng | Độ trễ trung bình và P95 từ duration được lưu. |
| Provider/model | Số request, lỗi API/schema, độ trễ, input/output token và số lượt thiếu usage theo provider/model. |
| Thu thập dữ liệu | Số crawl job, job lỗi và request đã ghi nhận. |
| Workflow | Execution ID reporting n8n đã lưu, backend workflow events và telemetry native gateway. |
| Ưu tiên xử lý | Kiểm tra lỗi provider, phân loại fallback, Agent thất bại hoặc job crawler lỗi. |

**Nguồn:** `retail.agent_runs` và attempts, `open_catalog.crawl_runs`, `retail.workflow_events`, `retail.native_attempts`.

Ví dụ, nếu provider trả lỗi, báo cáo đề xuất kiểm tra quota, timeout hoặc schema trước khi quyết định đổi model. Fallback có thể do chính sách local hoặc guardrail, không đồng nghĩa lỗi provider. Token chưa đo được để trống, không suy ra chi phí, quota còn lại hoặc tổng toàn bộ execution n8n.

![Theo dõi Agent và các lượt xử lý](docs/images/19-agent-center.webp)

#### 4.4. AI tham gia vào báo cáo như thế nào?

```mermaid
flowchart TD
    A["n8n yêu cầu lập báo cáo"] --> B["SQL/Python đọc dữ liệu và tính KPI"]
    B --> C["Snapshot evidence: số liệu, nguồn, kỳ và vấn đề"]
    C --> D{"Provider AI khả dụng?"}
    D -->|Có| E["LLM chọn tối đa 3 finding ID"]
    D -->|Không hoặc lỗi| F["Ưu tiên theo quy tắc local"]
    E --> G["Backend kiểm tra ID và schema"]
    G -->|Hợp lệ| H["Dựng báo cáo từ evidence gốc"]
    G -->|Không hợp lệ| F
    F --> H
    H --> I["Lưu báo cáo nháp, version, run ID và execution ID"]
    I --> J["Quản lý xem, chỉnh sửa, trình duyệt"]
    J --> K["Delivery sau phê duyệt"]
```

**Thiết kế quan trọng:** số liệu do SQL/Python tính, không do LLM sinh. Backend tạo danh sách finding có ID, số liệu, giải thích, hành động đề xuất và owner. Khi được cấu hình, LLM chỉ chọn tối đa ba finding có sẵn qua tool `read_report_findings`; không tự thêm KPI, viết SQL, tính lợi nhuận hay tạo số liệu. Nếu model lỗi hoặc bị giới hạn, báo cáo vẫn có thể được dựng bằng thứ tự ưu tiên local.

- Snapshot dữ liệu đọc trong giao dịch repeatable read; lưu evidence và phiên bản nội dung để đối chiếu.
- n8n prepare gắn khóa deterministic với execution ID và loại báo cáo; fingerprint kiểm tra snapshot trước khi lưu, replay không tạo thêm bản nháp.
- Copilot chỉ xác nhận thành công nhánh reporting khi có đủ ba report ID khác loại và execution ID tương ứng đã lưu.
- Mọi chỉnh sửa/phê duyệt và gửi đi thuộc quy trình Approval Center; không coi bản nháp là báo cáo đã gửi.

**Minh chứng:** execution #45 ngày 12/12/2026 thành công trong 3,526 giây và tạo ba báo cáo nháp theo log nghiệm thu. Thời gian này là một execution đã ghi nhận, không phải P95 hay mức tiết kiệm thời gian so với quy trình thủ công.

![n8n reporting execution #45](docs/images/20-n8n-execution-reporting.webp)

#### 4.5. Kiểm tra hệ thống, Browser QA và lịch sử Agent

**Kiểm tra hệ thống (Health Check):** OpenClaw kiểm tra API, giao diện, database và khả năng sẵn sàng của n8n. Kết quả giúp kỹ thuật khoanh vùng dịch vụ cần kiểm tra. Readiness không chứng minh tất cả nghiệp vụ đã hoạt động hay workflow đã publish.

**Kiểm thử website (Browser QA):** Playwright thực hiện kịch bản cố định trong phạm vi chỉ đọc. Copilot hiển thị kết quả từng bước và liên kết đến bằng chứng QA; quản lý không cần đọc log thô để biết nhóm chức năng nào có vấn đề.

| Nhóm kiểm tra | Phạm vi |
|---|---|
| API và storefront | Health API, tìm sản phẩm, thao tác giỏ. |
| Đăng nhập và quản trị | Kiểm tra quyền, dashboard/đơn hàng và Approval Center. |
| AI và giao diện | Chatbot, lỗi trình duyệt và giao diện mobile. |
| Checkout COD | Không tạo đơn trong suite chỉ đọc; BLOCKED theo chính sách. |

![Phạm vi nghiệm thu Browser QA](docs/images/admin-copilot-qa-scope.svg)

![Admin Copilot nhận kết quả Browser QA qua Groq, OpenClaw và n8n](docs/images/23-admin-copilot-browser-qa-result.webp)

Checkpoint 12/12/2026: execution #48 ghi nhận 8 PASS, 0 FAIL, 1 BLOCKED theo chính sách COD; phạm vi được phép chạy đạt 8/8. Ảnh ngày 14/12 ghi nhận lượt định tuyến Groq và các bước PASS nhìn thấy. Execution #51 là một lượt workflow thành công trong 13,196 giây, không dùng để suy ra SLA.

**Lịch sử Agent (Recent Runs):** đọc metadata các Agent gần đây, hiển thị thời gian và trạng thái; worker hiển thị tối đa 10 mục. Giao diện lưu và xem lại tối đa 10 lượt Copilot gần đây theo phạm vi staff. Không trả toàn bộ log, dữ liệu khách hoặc secret.

**Phân biệt với Incident Management:** OpenClaw còn có tool đọc kết quả QA và đề xuất sự cố từ evidence để người quản lý xem xét. Đó là khả năng của lớp Operations, không phải tác vụ thứ năm trong Copilot. Hệ thống không tự sửa source hoặc triển khai thay đổi sau khi phát hiện lỗi.

#### 4.6. Kiểm soát tài nguyên, độ tin cậy và quyền thực thi

| Bài toán kỹ thuật | Giải pháp đã triển khai |
|---|---|
| LLM chọn sai hoặc vượt quyền | Chỉ chấp nhận bốn mã tác vụ; lọc yêu cầu nhạy cảm/nguy hiểm, kiểm tra output; quy tắc dự phòng nếu provider lỗi. |
| Câu hỏi tiếng Việt “có ... không?” bị hiểu thành lệnh cấm | Sửa nhận diện câu nghi vấn cuối câu, giữ guardrail cho phủ định hoặc lệnh cấm thực sự; execution #47 ghi nhận Groq định tuyến QA đúng. |
| Đề xuất bị sửa hoặc dùng lại quá hạn | Token đề xuất ký HMAC, hạn 5 phút, gắn task/routing/request key và phạm vi staff. |
| Nhiều tác vụ trùng hoặc đồng thời | UUID request key, khóa giao dịch và chỉ một job Copilot running; giới hạn 12 job/giờ. |
| Worker nhận trùng hoặc bị gián đoạn | Claim bằng khóa row, theo dõi pending/claimed/completed; job chạy quá 8 phút được đánh dấu chưa xác định kết quả/thất bại. Không redispatch reporting khi chưa đối soát. |
| Tốn chi phí LLM | Nút tác vụ cố định không gọi model phân loại; câu tự nhiên dùng tối đa một lượt phân loại, có gate ngân sách và fallback. Không thử lại model thứ hai khi lần phân loại lỗi. |
| QA mất quyền đăng nhập | Cấu hình credential QA phù hợp và retest; phạm vi chỉ đọc vẫn giữ, COD không được mở quyền chỉ để tăng tỷ lệ PASS. |
| Gửi báo cáo nhầm hoặc trùng | Gắn phê duyệt với version/nội dung/đích nhận, kiểm trạng thái delivery; yêu cầu đối soát nếu kết quả gửi chưa rõ. |

<details>
<summary><b>Chi tiết kỹ thuật — API, định tuyến và công cụ</b></summary>

- `POST /api/v1/store/staff/copilot/plan`: phân loại câu tự nhiên, trả task và token đề xuất. Groq được ưu tiên nếu có cấu hình; Gemini được chọn khi Groq không được cấu hình. Không có credential/provider phù hợp thì dùng quy tắc.
- `POST /api/v1/store/staff/copilot/run`: xác minh phạm vi, lưu job; nút nhanh sử dụng tác vụ cố định đã được người dùng chọn.
- Worker dùng `claim` và `complete` nội bộ qua Operations credential. OpenClaw Gateway chạy loopback; danh sách tool được giới hạn như mục 5.
- `GET /api/v1/store/staff/copilot/recent` và `runs/{run_id}`: trả tiến trình và kết quả theo phạm vi staff. Frontend đọc lại trạng thái khi job đang chạy.
- Câu tự nhiên ngắn có thể được gửi tới provider đã bật, vì vậy giao diện cảnh báo không nhập thông tin cá nhân hoặc bí mật. Bộ lọc chỉ là lớp giảm rủi ro, không phải cam kết phát hiện mọi dữ liệu nhạy cảm.

[Copilot backend](retailops/store/copilot.py) · [Windows worker](retailops/copilot_worker.py) · [Reporting engine](retailops/store/reporting.py) · [Native reporting gateway](retailops/store/native_reporting.py) · [Admin Copilot UI](frontend/src/AdminCopilot.tsx).

</details>

#### 4.7. Kết quả thực tế và giới hạn

| Hạng mục | Bằng chứng |
|---|---|
| Health / Gateway | Lượt health tại checkpoint V4 ghi nhận readiness. |
| Báo cáo quản trị | Execution #45: 3 bản nháp Sales, Admin và AI Ops. |
| LLM routing | Execution #47: Groq nhận diện đúng yêu cầu kiểm thử website. |
| Browser QA | Execution #48: 8/8 PASS trong phạm vi đọc, COD BLOCKED. |
| Telegram | Ảnh nhận báo cáo Sales sau phê duyệt; chưa đối chiếu độc lập message ID/outbox. |
| Regression | 31 Python tests mục tiêu V4, 9 Node contracts và TypeScript check đạt ở checkpoint; full CI 231 tests PASS ở đợt Conversation Memory sau đó. |

**Giới hạn:** chưa đo thời gian tiết kiệm cho nhân viên, ROI, MTTR hoặc tải đồng thời của Copilot; không sử dụng benchmark Shopping Assistant để suy ra hiệu năng Copilot. Gemini fallback của riêng Copilot V4 chưa có bằng chứng nghiệm thu thực tế đầy đủ. Bốn lịch Master vẫn tắt tại checkpoint 15/12/2026; không tuyên bố tự động chạy theo giờ. Copilot chỉ thực hiện tác vụ giới hạn, không phải hệ thống tự sửa lỗi hoặc tự ra quyết định kinh doanh.

[Chi tiết Copilot V4](docs/ADMIN_COPILOT_V4.md) · [Thiết kế các báo cáo và nguồn KPI](docs/REPORTING_AGENTS.md) · [Nghiệm thu V4](docs/RELEASE_V4.md) · [Kết quả CI đợt 15/12](https://github.com/taiiswibu/retailops-ai/actions/runs/49506679397).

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
| Admin Agent (Admin/Inventory report) | Tổng hợp tồn kho, catalog và vấn đề cần xem xét; phân biệt với workflow Inventory riêng. |
| AI Operations Agent | Theo dõi lượt thực thi AI và tình trạng vận hành. |
| System Health | Kiểm tra các dịch vụ có sẵn sàng hay không. |
| Browser QA | Kiểm tra các chức năng trên trình duyệt. |

![Agent Center](docs/images/19-agent-center.webp)

*Agent Center: chọn công việc, kỳ báo cáo và xem kết quả.*

![n8n reporting execution](docs/images/20-n8n-execution-reporting.webp)

*Execution #45 thành công trong 3,526 giây, tạo ba bản nháp báo cáo theo log nghiệm thu.*

Hệ thống cũng đã chuẩn bị bốn lịch: 08:00 báo cáo kho, 12:00 kiểm tra hệ thống, 18:00 báo cáo bán hàng và 21:00 báo cáo AI Operations. Tại checkpoint 15/12/2026, cả bốn lịch vẫn tắt; chưa có bằng chứng thực thi theo giờ. Báo cáo theo lịch vẫn cần được duyệt trước khi gửi.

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
