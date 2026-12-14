# RetailOps AI

**Intelligent Retail Data Platform & AI Automation**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-087EA4?logo=react&logoColor=white) ![n8n](https://img.shields.io/badge/n8n-Automation-EA4B71?logo=n8n&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

Nền tảng quản trị bán lẻ local-first kết hợp **Data Engineering, Business Intelligence, Hybrid RAG và AI Workflow Automation**. RetailOps AI đưa dữ liệu sản phẩm, tồn kho, đơn hàng và giao dịch lịch sử vào một hệ thống có thể truy vết, phục vụ ứng dụng thương mại điện tử, dashboard quản trị và trợ lý AI.

> **V4 · LIVE ONLY · PORTFOLIO MÔ PHỎNG.** Dự án cá nhân, không kinh doanh, thanh toán hoặc giao hàng thật. LIVE là bản chạy chính thức của portfolio. Dữ liệu nghiệp vụ mô phỏng được phân biệt với dữ liệu tham chiếu có nguồn; số liệu và ảnh minh chứng là các checkpoint, không phải telemetry realtime.

![RetailOps AI Storefront](docs/images/01-storefront.webp)

*Storefront — giao diện tìm kiếm, lọc và mua sắm trên hệ thống LIVE.*

[Kiến trúc](docs/ARCHITECTURE.md) · [Data model](docs/DATA_MODEL.md) · [Nghiệm thu V4](docs/RELEASE_V4.md) · [License](LICENSE)

## Mục lục

- [Tổng quan dự án](#tổng-quan-dự-án)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Data Engineering & Analytics](#data-engineering--analytics)
- [AI Engineering](#ai-engineering)
- [Workflow Automation](#workflow-automation)
- [Ứng dụng nghiệp vụ](#ứng-dụng-nghiệp-vụ)
- [Technology Stack](#technology-stack)
- [Testing & Validation](#testing--validation)
- [Security & Limitations](#security--limitations)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Author](#author)

## Tổng quan dự án

Dữ liệu catalog, tồn kho, đơn hàng và báo cáo cần nhất quán, có nguồn gốc rõ ràng và được phân quyền. RetailOps AI mô hình hóa bài toán này bằng một nền tảng end-to-end, thay vì xây dựng chatbot hoặc dashboard độc lập.

| Phân hệ | Bài toán giải quyết |
|---|---|
| Data Platform | Chuẩn hóa dữ liệu nhiều nguồn, kiểm tra chất lượng, lưu snapshot và provenance. |
| Storefront | Tìm sản phẩm, giỏ hàng và lịch sử đơn theo tài khoản. |
| Backoffice | Quản lý catalog, giá bán, nhập kho, tồn, đơn hàng và phân quyền. |
| Analytics | KPI nghiệp vụ, phân tích lịch sử, khách hàng và sản phẩm. |
| Shopping Assistant | Tìm và tư vấn sản phẩm dựa trên dữ liệu được truy xuất. |
| Admin Copilot | Chuyển yêu cầu tiếng Việt thành tác vụ có phạm vi xác định. |
| Automation & QA | Điều phối báo cáo, phê duyệt, delivery và kiểm tra website. |

## Kiến trúc hệ thống

```mermaid
flowchart TB
    subgraph DATA["Data Engineering"]
        SRC["Catalog sources / UCI Online Retail II"] --> ETL["Python / SQL ingestion"]
        ETL --> DQ["Validation / provenance / snapshots"]
        DQ --> PG[("PostgreSQL")]
    end
    subgraph APP["Application"]
        STORE["React Storefront"] --> API["FastAPI modular monolith"]
        ADMIN["React Admin Portal"] --> API
        API --> PG
        PG --> BI["SQL / Python analytics"]
        BI --> API
    end
    subgraph AI["Applied AI"]
        API --> RAG["Hybrid retrieval: lexical + E5 ONNX + RRF"]
        RAG --> PG
        RAG -.-> LLM["Groq / Gemini"]
        API --> PLAN["Bounded task planner"]
        PLAN -.-> LLM
    end
    subgraph OPS["Orchestration & Quality"]
        PLAN --> CONFIRM["Staff confirmation"]
        CONFIRM --> JOBS[("agent_runs")]
        JOBS --> WORKER["Windows worker"]
        WORKER --> OC["OpenClaw tools"]
        OC --> API
        OC --> N8N["n8n Master"]
        N8N --> API
        N8N --> QA["Fixed Playwright / Edge QA"]
        QA -.-> WORKER
        API --> APPROVAL["Approval Center"]
        APPROVAL --> OUTBOX["Delivery outbox"]
        OUTBOX --> N8N
        N8N --> TG["Private Telegram"]
    end
```

FastAPI modular monolith tập trung transaction và nghiệp vụ; PostgreSQL là nguồn dữ liệu chuẩn; n8n điều phối workflow; OpenClaw cung cấp công cụ giới hạn. Embedding chạy ONNX trên CPU, cache vector trong RAM, không cần vector database riêng. Hệ thống dùng một runtime LIVE để giảm số dịch vụ phải vận hành.

## Data Engineering & Analytics

```mermaid
flowchart LR
    A["Catalog / historical files"] --> B["Ingestion"]
    B --> C["Clean & validate"]
    C --> D["Map schema / provenance"]
    D --> E[("PostgreSQL")]
    E --> F["SQL / Python analytics"]
    F --> G["Dashboard / reports"]
    E --> H["Product retrieval"]
```

- **Ingestion:** Python và SQL thu thập, chuẩn hóa, nạp catalog và UCI Online Retail II theo snapshot.
- **Data Quality:** bảo toàn dòng trùng hợp lệ, hoàn/hủy và null semantics; kiểm quy cách, nguồn giá, mã sản phẩm và trạng thái dữ liệu.
- **Provenance:** giữ SHA, snapshot, sheet và row khi áp dụng; không tự chuyển giá tham chiếu thành giá bán.
- **Storage:** transaction, ledger và idempotency hỗ trợ đối soát; các nhóm schema gồm `historical`, `open_catalog`, `retail`, `auth`, `automation` và `sandbox` (phạm vi cách ly/lịch sử).
- **Analytics:** SQL/Python tính KPI, phân tích sản phẩm, RFM, segmentation và forecast; historical GBP tách biệt nghiệp vụ VND.

### Quy mô dữ liệu tại checkpoint

| Chỉ số | Giá trị |
|---|---:|
| Dòng giao dịch historical UCI (active snapshot trước V4) | 1.067.001 |
| SKU portfolio | 118 |
| Giá đã duyệt có nguồn | 98 |
| Giá giả định có provenance riêng | 20 |
| Tồn khả dụng lúc seed portfolio | 11.800 đơn vị |

Đây không phải số lượng hàng hoặc doanh thu thực. Chi tiết: [Progress](docs/PROGRESS.md).

![Admin Dashboard](docs/images/04-admin-dashboard.webp)

*Dashboard — tổng quan catalog, đơn hàng và cảnh báo kho tại thời điểm chụp.*

![Retail order value report](docs/images/18-report-order-value.webp)

*Báo cáo Đơn và giá trị — bộ lọc thời gian, hai đơn và giá trị nhóm đơn 44.100 VND tại thời điểm chụp. Không đồng nhất giá trị nhóm đơn với doanh thu kế toán.*

## AI Engineering

### Shopping Assistant — Hybrid RAG

Trợ lý kết hợp truy xuất từ khóa và ngữ nghĩa, thay vì dựa hoàn toàn vào kiến thức của mô hình ngôn ngữ.

```mermaid
flowchart TD
    Q["Yêu cầu người dùng"] --> FILTER["Query constraints / eligibility"]
    FILTER --> L["Lexical ranking"]
    FILTER --> V["E5 embeddings / ONNX CPU"]
    V --> C["Cosine similarity"]
    L --> RRF["Reciprocal Rank Fusion"]
    C --> RRF
    RRF --> TOP["Ranked product IDs"]
    TOP --> SQL["Current price / stock from PostgreSQL"]
    SQL --> RESP["Local response or bounded LLM generation"]
    RESP --> UI["Shopping Assistant"]
```

- **Embedding:** multilingual-e5-small, vector 384 chiều, chuẩn hóa L2 và cosine similarity, xử lý bằng ONNX Runtime trên CPU.
- **Ranking:** RRF hợp nhất hai danh sách xếp hạng; lọc ứng viên theo điều kiện nghiệp vụ trước khi tư vấn.
- **Grounding:** đọc giá/tồn từ SQL hiện hành; cache vector không lưu giá hoặc đơn hàng. Keyword fallback khi embedding không khả dụng.
- **Generation:** Groq/Gemini theo cấu hình và quota; local fast path cho tác vụ phù hợp. Không cấp quyền tự đặt hàng cho mô hình.

<p align="center"><img src="docs/images/22-shopping-assistant-rag.webp" width="520" alt="Shopping Assistant lọc nước uống dưới 20.000 đồng"></p>

*Ví dụ thực tế: truy vấn nước uống dưới 20.000 đồng trả sản phẩm, giá và tồn catalog hiện hành. Ảnh chứng minh phản hồi dựa trên catalog; không tự xác nhận semantic retrieval hoặc provider được sử dụng ở lượt này.*

<details>
<summary>Giao diện Shopping Assistant</summary>

![Shopping Assistant interface](docs/images/03-shopping-assistant.webp)

*Các truy vấn gợi ý và giao diện trao đổi với trợ lý.*

</details>

[Shopping Assistant](docs/SHOPPING_ASSISTANT.md) · [Retrieval implementation](retailops/store/shopping_retrieval.py)

### Admin Copilot — LLM Task Routing & Tool Calling

Copilot phân loại yêu cầu tiếng Việt thành một tác vụ trong allowlist. Staff xác nhận phạm vi trước khi worker gọi OpenClaw và n8n thực thi. Đây là bounded task routing, không phải agent tự lập chuỗi hành động tùy ý.

```mermaid
sequenceDiagram
    actor Staff as Nhân viên
    participant API as Admin Copilot API
    participant LLM as Groq / Gemini
    participant W as Windows worker
    participant OC as OpenClaw
    participant N8N as n8n Master
    Staff->>API: Kiểm tra website
    API->>LLM: Phân loại tác vụ
    LLM-->>API: QA
    API-->>Staff: Đề xuất và phạm vi
    Staff->>API: Xác nhận
    API->>API: Lưu job UUID
    W->>API: Claim job
    W->>OC: Gọi tool được phép
    OC->>N8N: Điều phối Browser QA
    N8N-->>OC: Execution / QA evidence
    OC-->>W: Kết quả
    W->>API: Hoàn tất job
    API-->>Staff: Trạng thái và bằng chứng
```

Bốn nhóm tác vụ: health, Browser QA, báo cáo quản trị và lịch sử gần đây. Có fallback theo quy tắc. OpenClaw không được cấp shell, SQL tùy ý, deploy hay quyền gửi Telegram trực tiếp.

![Groq Copilot QA result](docs/images/23-admin-copilot-browser-qa-result.webp)

*Admin Copilot — lượt kiểm thử 23:23 ngày 14/12/2026 hiển thị LLM Groq, OpenClaw và n8n Browser QA PASS; các hạng mục xuất hiện trong ảnh đều PASS. Ảnh không hiển thị toàn bộ danh sách hoặc run ID.*

<details>
<summary>Giao diện đề xuất tác vụ và Gateway</summary>

![Admin Copilot](docs/images/07-admin-copilot.webp)

*Giao diện đề xuất và xác nhận phạm vi.*

![OpenClaw Gateway](docs/images/11-openclaw-gateway.webp)

*Tổng quan hoạt động và kết nối Gateway.*

</details>

Execution #47 trước đó chứng minh Groq chọn Browser QA, execution #48 đạt toàn bộ phạm vi read-only theo log nghiệm thu. Xem [Release V4](docs/RELEASE_V4.md).

## Workflow Automation

Một n8n Master Workflow (`RetailOpsDay3Master`) điều phối dữ liệu SQL, report drafts, Browser QA và delivery. Source V4 có 94 node; bản nháp đã stage theo checkpoint.

![n8n Master Workflow](docs/images/09-n8n-master-workflow.webp)

*Canvas Master Workflow; ảnh editor không xác nhận lịch đã publish.*

| Nhánh | Chức năng |
|---|---|
| Sales Agent | Tổng hợp đơn và giá trị theo kỳ. |
| Admin / Inventory Agent | Tổng hợp catalog, tồn kho và ngoại lệ. |
| AI Operations Agent | Tổng hợp evidence vận hành AI. |
| System Health | Kiểm tra trạng thái dịch vụ. |
| Browser QA | Điều phối kiểm thử cố định, lưu run ID và bằng chứng. |
| Approval / Delivery | Gửi báo cáo đã duyệt đúng phiên bản và đích qua outbox. |

![Agent Center](docs/images/19-agent-center.webp)

*Agent Center — chọn kỳ báo cáo, theo dõi lượt chạy và xem kết quả. Chạy xong không đồng nghĩa đã duyệt hoặc gửi.*

![n8n reporting execution 45](docs/images/20-n8n-execution-reporting.webp)

*Execution #45 ngày 12/12/2026: Succeeded trong 3,526 giây; theo log nghiệm thu đã tạo ba report drafts.*

### Human-in-the-loop reporting & Telegram

```mermaid
flowchart LR
    A["Manual request / configured schedule"] --> B["SQL evidence"]
    B --> C["Report draft"]
    C --> D{"Staff approval"}
    D -->|Approve| E["Version + digest + destination"]
    D -->|Revise| C
    E --> F["Delivery outbox"]
    F --> G["n8n delivery"]
    G --> H["Private Telegram"]
```

Báo cáo gắn actor, version và destination digest. Checkpoint giúp tránh gửi trùng; trạng thái không xác định cần đối soát, không retry mù. Nhân viên đọc evidence trước quyết định.

![Approval Center](docs/images/17-approval-center.webp)

*Approval Center — Sales Agent hiển thị Đã gửi, AI Ops Agent hiển thị Đã duyệt; trạng thái theo từng phiên bản báo cáo.*

<p align="center"><img src="docs/images/21-telegram-delivery.webp" width="520" alt="Báo cáo Sales Agent đã nhận trên Telegram"></p>

*Telegram — tin báo cáo Sales Agent đã nhận, mang nhãn PORTFOLIO và mô tả nguồn SQL, phạm vi, số liệu mô phỏng. Ảnh đã cắt phần hồ sơ bot để không công khai định danh. Có bằng chứng nhận tin và trạng thái Đã gửi trên UI; message ID/outbox chưa được đối chiếu độc lập.*

### Scheduled Automation

| Giờ (Asia/Ho_Chi_Minh) | Tác vụ |
|---|---|
| 08:00 | Inventory snapshot |
| 12:00 | System Health |
| 18:00 | Sales report draft |
| 21:00 | AI Operations report draft |

Schedule trong Git mặc định tắt. Bản nháp đã staged; chưa có bằng chứng đủ về publish và execution theo giờ. [Thiết kế schedule](docs/SCHEDULE_AUTOMATION_V4.md).

## Ứng dụng nghiệp vụ

### Storefront & Product Detail

Storefront hiển thị sản phẩm, quy cách, giá bán và tồn khả dụng từ hệ thống. Giỏ hàng và lịch sử đơn gắn với tài khoản phù hợp; backend xác nhận quyền, giá và tồn khi xử lý nghiệp vụ.

![Product detail](docs/images/16-storefront-product-detail.webp)

*Chi tiết sản phẩm — giá 69.000 VND, quy cách 237 ml và tồn 100 pack theo dữ liệu portfolio tại thời điểm chụp.*

### Inventory & Order Management

```mermaid
flowchart LR
    PO["Purchase Order"] --> APPROVE["Approval"]
    APPROVE --> GR["Goods Receipt"]
    GR --> LOT["Inventory Lot"]
    LOT --> LEDGER["Stock Ledger"]
    LEDGER --> BAL["Available Balance"]
    BAL --> RES["Order Reservation"]
    RES --> FUL["Fulfill / release"]
    FUL --> LEDGER
```

Giá bán cần được duyệt; tồn bán được phụ thuộc tồn, reservation và trạng thái lô. Các giao dịch trên LIVE thuộc phạm vi portfolio mô phỏng.

![Inventory Management](docs/images/05-inventory-management.webp)

*Bảng tồn theo SKU — tồn kho, đang giữ, khả dụng và điều kiện bán.*

### System Monitoring & Browser QA

Worker chạy kịch bản Playwright/Edge cố định, lưu execution, revision và các trạng thái PASS/FAIL/BLOCKED. Kiểm thử LIVE chỉ đọc, không tạo đơn hàng; bằng chứng hỗ trợ phân tích sự cố, không tự sửa production.

![System Monitoring](docs/images/15-system-monitoring.webp)

*Giám sát PostgreSQL, FastAPI, n8n và cấu hình tích hợp.*

![Browser QA & Incident](docs/images/14-browser-qa.webp)

*Lịch sử Browser QA — trạng thái tổng BLOCKED phản ánh ngoại lệ COD; execution #48 đạt 8/8 trong scope read-only theo log nghiệm thu.*

![n8n execution 51](docs/images/24-n8n-execution-browser-qa.webp)

*Lịch sử Master execution #51 ngày 14/12/2026, 23:23:20: Succeeded trong 13,196 giây. Đây là bằng chứng workflow thực thi, không thay thế kết quả từng kiểm tra browser hoặc chứng minh schedule chạy theo giờ.*

Ảnh minh chứng được ghi nhận trong các checkpoint 13–14/12/2026. Những số liệu nghiệp vụ xuất hiện trong ảnh đều thuộc phạm vi portfolio mô phỏng.

## Technology Stack

| Tầng | Công nghệ | Vai trò |
|---|---|---|
| Data Engineering | Python, SQL, requests, openpyxl | Ingestion, chuẩn hóa, snapshot, chất lượng. |
| Data Platform | PostgreSQL 16, psycopg | Lưu trữ, transaction, ledger, analytics. |
| Backend | FastAPI, Pydantic, HTTPX | API, validation và tích hợp. |
| Analytics | NumPy, scikit-learn, SQL | KPI, segmentation và forecast. |
| AI / Retrieval | multilingual-e5-small, ONNX Runtime, NumPy, Groq/Gemini | Hybrid retrieval và LLM hỗ trợ. |
| Frontend | React, TypeScript, Vite, Tailwind CSS, ECharts | Storefront, admin và dashboard. |
| Automation | n8n, OpenClaw, Windows worker, Telegram | Orchestration, bounded tools và delivery. |
| QA / Runtime | pytest, Node.js tests, Playwright/Edge, Docker Compose, GitHub Actions | Kiểm thử, runtime và CI. |

## Testing & Validation

| Kiểm tra | Kết quả / evidence |
|---|---|
| Python targeted regression | **31/31 PASS** · 2,29 giây |
| Node.js contracts | **9/9 PASS** · 135,4 ms |
| TypeScript | **PASS** · `tsc --noEmit` |
| LIVE Browser QA #48 | **8/8 PASS trong scope read-only**, 0 FAIL |
| Checkout COD | BLOCKED theo policy LIVE chỉ đọc |
| n8n reporting #45 | 3 report drafts theo log, Succeeded trên UI |
| LLM routing #47 | Groq chọn đúng Browser QA theo log |
| Copilot 14/12 | LLM Groq, Gateway và n8n Browser QA PASS trên ảnh |
| n8n Master #51 | Succeeded · 13,196 giây theo ảnh |
| Telegram | Ảnh tin nhận và Approval Center Đã gửi; chưa đối chiếu message ID/outbox |

Kết quả contract và Browser QA #48 theo log chủ máy ngày 12/12/2026; các ảnh bổ sung ghi nhận ngày 14/12/2026. Chưa chạy full PostgreSQL regression V4. [Bằng chứng nghiệm thu](docs/RELEASE_V4.md).

## Security & Limitations

- Authentication, RBAC và ownership ở backend; token operations tách khỏi staff/service.
- LLM đề xuất trong allowlist; staff xác nhận tác vụ và phê duyệt phiên bản/đích gửi phù hợp.
- Không commit secret, session, credential hoặc dữ liệu khách hàng. Runtime loopback phục vụ local portfolio.
- Không suy ra ROI, SLA hoặc doanh thu thực từ dữ liệu seed và kết quả kiểm thử.
- Chưa nghiệm thu full PostgreSQL regression V4, Gemini fallback thực, lịch theo giờ và receipt delivery độc lập. Checkout ghi đơn không thuộc QA LIVE read-only.

**Trạng thái kỹ thuật:** V4 Release Candidate. Không chứng nhận production.

## Repository Structure

```text
retailops/          Backend, ingestion, analytics, commerce, AI
frontend/           React Storefront / Admin Portal
sql/                PostgreSQL migrations
workflows/          n8n Master và định nghĩa workflow
openclaw/           Plugin và tool contracts
qa/                 Browser QA và Node.js tests
tests/              Python regression tests
docs/               Kiến trúc, data model, runbook, evidence
  images/           Screenshot minh chứng LIVE
compose*.yaml       Cấu hình local runtime
```

[Data Model](docs/DATA_MODEL.md) · [SQL migrations](sql/)

## Getting Started

Dành cho máy mới, không chạy lại trên LIVE đang hoạt động. Cần Windows/PowerShell, Docker Desktop, Python 3.12, Node.js/npm. Model ONNX, OpenClaw, nguồn dữ liệu và provider cần cấu hình bổ sung; clone mới không tự có catalog hoặc dữ liệu historical.

```powershell
git clone https://github.com/taiiswibu/retailops-ai.git
Set-Location retailops-ai
git switch feature/live-only
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix frontend
```

Đặt credential riêng theo `.env.example`, đặc biệt PostgreSQL password và n8n encryption key. Không ghi đè credential hoặc volume hiện có. Khởi động stack và frontend trong terminal riêng:

```powershell
docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml up -d --build --wait db automation-api n8n
npm.cmd run build --prefix frontend
npm.cmd run preview --prefix frontend
```

API chạy migrations khi khởi động. Tạo admin đầu tiên trên database mới theo [Staff Authentication](docs/STAFF_AUTHENTICATION.md). Workflow, OpenClaw và các credential tùy chọn theo [runbook V4](docs/RELEASE_V4.md). Không tự publish schedule. Các launcher cá nhân `start.ps1`, `status.ps1`, `stop.ps1` không nằm trong Git.

| Dịch vụ | Địa chỉ local |
|---|---|
| Frontend | [Storefront](http://127.0.0.1:4173/#/store) · [Admin](http://127.0.0.1:4173/#/admin) |
| API | http://127.0.0.1:8000/docs |
| PostgreSQL | `127.0.0.1:55432` |
| n8n | http://127.0.0.1:5678 |
| OpenClaw readiness | http://127.0.0.1:18789/readyz khi Gateway được cấu hình |

Dừng frontend bằng `Ctrl+C`; dừng Compose bằng `docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml stop`. Dừng worker/Gateway theo runbook nếu khởi động riêng. Lệnh stop giữ dữ liệu và volume.

## Author

**Võ Văn Tài** — Data Engineering & AI Engineering  
GitHub: [taiiswibu](https://github.com/taiiswibu)

[License](LICENSE)
