# RetailOps AI

**Intelligent Retail Data Platform & AI Automation**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-087EA4?logo=react&logoColor=white) ![n8n](https://img.shields.io/badge/n8n-Automation-EA4B71?logo=n8n&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

Nền tảng quản trị bán lẻ local-first tích hợp **Data Engineering, Business Intelligence, Hybrid RAG và AI Workflow Automation**. RetailOps AI kết nối dữ liệu sản phẩm, kho, đơn hàng và giao dịch lịch sử với ứng dụng thương mại điện tử, dashboard quản trị và các trợ lý AI có kiểm soát.

> **V4 · LIVE ONLY · PORTFOLIO MÔ PHỎNG.** Đây là dự án cá nhân, không kinh doanh, thanh toán hoặc giao hàng thật. LIVE là bản chạy chính thức của portfolio; dữ liệu nghiệp vụ mô phỏng được phân biệt với dữ liệu tham chiếu có nguồn. Các số liệu và ảnh là checkpoint tại thời điểm ghi nhận.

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

Trong một hệ thống bán lẻ, dữ liệu catalog, tồn kho, đơn hàng và báo cáo phải nhất quán, có nguồn gốc rõ ràng và được phân quyền. RetailOps AI mô hình hóa bài toán này trên một nền tảng thống nhất thay vì xây dựng các chatbot hoặc dashboard độc lập.

| Phân hệ | Bài toán giải quyết |
|---|---|
| Data Platform | Chuẩn hóa dữ liệu nhiều nguồn, kiểm tra chất lượng, lưu snapshot và provenance. |
| Storefront | Tìm kiếm sản phẩm, giỏ hàng và lịch sử đơn theo tài khoản. |
| Backoffice | Quản lý catalog, giá bán, nhập kho, tồn, đơn hàng và phân quyền. |
| Analytics | Theo dõi KPI nghiệp vụ, phân tích dữ liệu lịch sử, khách hàng và sản phẩm. |
| Shopping Assistant | Tìm và tư vấn sản phẩm dựa trên dữ liệu được truy xuất. |
| Admin Copilot | Chuyển yêu cầu tiếng Việt thành tác vụ hệ thống có phạm vi xác định. |
| Automation & QA | Điều phối báo cáo, phê duyệt, gửi thông báo và kiểm tra website. |

## Kiến trúc hệ thống

```mermaid
flowchart TB
    subgraph DATA["Data Engineering"]
        SRC["Catalog sources / UCI Online Retail II"] --> ETL["Python / SQL ingestion"]
        ETL --> DQ["Validation / provenance / snapshots"]
        DQ --> PG[("PostgreSQL")]
    end
    subgraph APP["Application"]
        STORE["React Storefront"]
        ADMIN["React Admin Portal"]
        API["FastAPI modular monolith"]
        STORE --> API
        ADMIN --> API
        API --> PG
        PG --> BI["SQL / Python analytics"]
        BI --> API
    end
    subgraph AI["Applied AI"]
        RAG["Hybrid retrieval: lexical + E5 ONNX + RRF"]
        LLM["Groq / Gemini"]
        PLAN["Bounded task planner"]
        API --> RAG
        RAG --> PG
        RAG -. "optional generation" .-> LLM
        API --> PLAN
        PLAN -. "task classification" .-> LLM
    end
    subgraph OPS["Orchestration & Quality"]
        CONFIRM["Staff confirmation"]
        JOBS[("agent_runs")]
        WORKER["Windows worker"]
        OC["OpenClaw tools"]
        N8N["n8n Master"]
        QA["Playwright / Edge"]
        PLAN --> CONFIRM
        CONFIRM --> JOBS
        JOBS --> WORKER
        WORKER --> OC
        OC --> API
        OC --> N8N
        N8N --> API
        N8N --> QA
        QA -. "fixed host runner / evidence" .-> WORKER
        API --> APPROVAL["Approval Center"]
        APPROVAL --> OUTBOX["Delivery outbox"]
        OUTBOX --> N8N
        N8N --> TG["Private Telegram"]
    end
```

**Quyết định thiết kế:** FastAPI modular monolith tập trung transaction và nghiệp vụ; PostgreSQL là nguồn dữ liệu chuẩn; n8n điều phối workflow; OpenClaw chỉ cung cấp công cụ đã giới hạn. Embedding chạy ONNX trên CPU, lưu cache trong RAM, không cần vector database riêng. Một runtime LIVE giúp giảm số dịch vụ và tài nguyên phải vận hành.

## Data Engineering & Analytics

### Data pipeline

```mermaid
flowchart LR
    A["Catalog / historical files"] --> B["Ingestion"]
    B --> C["Clean & validate"]
    C --> D["Map schema / source metadata"]
    D --> E[("PostgreSQL")]
    E --> F["SQL analytics"]
    F --> G["Dashboard / report"]
    E --> H["Product retrieval"]
```

- **Ingestion:** Python và SQL thu thập, chuẩn hóa và nạp nguồn catalog cùng tập dữ liệu UCI Online Retail II theo snapshot.
- **Data Quality:** bảo toàn dòng trùng hợp lệ, hoàn/hủy và null semantics; kiểm tra quy cách, nguồn giá, mã sản phẩm và trạng thái dữ liệu.
- **Provenance:** giữ SHA, snapshot, sheet và row khi áp dụng; giá tham chiếu không tự động trở thành giá bán đã duyệt.
- **Storage:** PostgreSQL quản lý historical, catalog, retail, authentication và automation; transaction, ledger và idempotency hỗ trợ đối soát.
- **Analytics:** SQL/Python tính KPI, phân tích sản phẩm, RFM, segmentation và forecast. Dữ liệu historical dùng GBP, tách biệt với dữ liệu nghiệp vụ VND.

### Quy mô dữ liệu tại checkpoint

| Chỉ số | Giá trị |
|---|---:|
| Dòng giao dịch historical UCI (active snapshot ở checkpoint trước V4) | 1.067.001 |
| SKU portfolio | 118 |
| Giá đã duyệt có nguồn | 98 |
| Giá giả định có provenance riêng | 20 |
| Tồn khả dụng lúc seed portfolio | 11.800 đơn vị |

Các chỉ số trên không phải doanh thu hay số lượng hàng thật. Số liệu hiện hành được truy xuất từ LIVE API/SQL. Chi tiết và mốc dữ liệu: [Progress](docs/PROGRESS.md).

![Dashboard quản trị RetailOps AI](docs/images/04-admin-dashboard.webp)

*Admin Dashboard — tổng hợp dữ liệu đơn hàng, catalog và cảnh báo kho tại thời điểm chụp.*

## AI Engineering

### Shopping Assistant — Hybrid RAG

Trợ lý mua sắm kết hợp truy xuất từ khóa với tìm kiếm ngữ nghĩa, thay vì dựa hoàn toàn vào kiến thức của mô hình ngôn ngữ.

```mermaid
flowchart TD
    Q["Yêu cầu người dùng"] --> FILTER["Eligibility / query constraints"]
    FILTER --> L["Lexical ranking"]
    FILTER --> V["E5 embeddings: ONNX CPU"]
    V --> C["Cosine similarity"]
    L --> RRF["Reciprocal Rank Fusion"]
    C --> RRF
    RRF --> TOP["Ranked product IDs"]
    TOP --> SQL["Read current price / stock from PostgreSQL"]
    SQL --> RESPONSE["Local response or bounded LLM generation"]
    RESPONSE --> UI["Shopping Assistant"]
```

- **Embedding:** multilingual-e5-small, vector 384 chiều, chuẩn hóa L2 và cosine similarity; xử lý trên CPU bằng ONNX Runtime.
- **Ranking:** RRF hợp nhất lexical và semantic rankings; lọc theo điều kiện nghiệp vụ trước khi tư vấn.
- **Grounding:** giá và tồn lấy từ nguồn SQL hiện hành, không lấy từ cache embedding. Cache chỉ lưu vector; khi embedding không khả dụng, dùng keyword fallback.
- **LLM:** Groq/Gemini theo cấu hình và quota; đường trả lời local cho các tác vụ xác định được. Không cấp quyền đặt hàng tùy ý cho mô hình.

![Shopping Assistant RetailOps AI](docs/images/03-shopping-assistant.webp)

*Giao diện Shopping Assistant — các truy vấn gợi ý và khu vực trao đổi với trợ lý. Ảnh minh họa giao diện; không tự chứng minh chất lượng retrieval.*

Chi tiết: [Shopping Assistant](docs/SHOPPING_ASSISTANT.md) · [Retrieval implementation](retailops/store/shopping_retrieval.py).

### Admin Copilot — LLM Task Routing & Tool Calling

Admin Copilot tiếp nhận yêu cầu tiếng Việt, dùng LLM đề xuất **một tác vụ trong allowlist**, sau đó nhân viên xác nhận trước khi thực thi. Đây là bounded task routing, không phải agent tự quyết định và triển khai chuỗi hành động tùy ý.

```mermaid
sequenceDiagram
    actor Staff as Nhân viên
    participant API as Admin Copilot API
    participant LLM as Groq / Gemini
    participant W as Windows worker
    participant OC as OpenClaw
    participant N8N as n8n Master
    Staff->>API: Yêu cầu kiểm tra website
    API->>LLM: Phân loại tác vụ trong allowlist
    LLM-->>API: QA
    API-->>Staff: Đề xuất tác vụ và phạm vi
    Staff->>API: Xác nhận
    API->>API: Lưu job có UUID
    W->>API: Claim job
    W->>OC: Gọi tool được phép
    OC->>N8N: Điều phối Browser QA
    N8N-->>OC: Execution / QA evidence
    OC-->>W: Kết quả
    W->>API: Hoàn tất job
    API-->>Staff: Trạng thái và bằng chứng
```

Bốn nhóm tác vụ: kiểm tra health, Browser QA, báo cáo quản trị và lịch sử gần đây. Nếu LLM không khả dụng, hệ thống có fallback theo quy tắc. OpenClaw không được cấp shell, SQL tùy ý, deploy hay quyền gửi Telegram trực tiếp.

![Admin Copilot](docs/images/07-admin-copilot.webp)

*Admin Copilot — giao diện đề xuất và xác nhận tác vụ giới hạn.*

![OpenClaw Gateway](docs/images/11-openclaw-gateway.webp)

*OpenClaw Gateway — tổng quan hoạt động và kết nối trong phiên chạy LIVE.*

Theo log nghiệm thu, execution #47 xác nhận Groq đã chọn đúng Browser QA; execution #48 xác nhận retest phạm vi read-only thành công.

## Workflow Automation

Một n8n Master Workflow (`RetailOpsDay3Master`) điều phối các tác vụ được cho phép, kết nối dữ liệu SQL, report drafts, Browser QA và delivery. Source V4 có 94 node; bản nháp đã được stage theo checkpoint.

![n8n Master Workflow](docs/images/09-n8n-master-workflow.webp)

*Master Workflow — canvas editor tại thời điểm chụp, không phải bằng chứng schedule đã publish.*

| Nhánh | Chức năng |
|---|---|
| Sales Agent | Tổng hợp số liệu bán hàng theo phạm vi ngày. |
| Admin / Inventory Agent | Tổng hợp tình hình catalog, tồn kho và ngoại lệ. |
| AI Operations Agent | Tổng hợp evidence vận hành AI. |
| System Health | Kiểm tra trạng thái các dịch vụ. |
| Browser QA | Điều phối kiểm thử cố định, lưu run ID và bằng chứng. |
| Approval / Delivery | Gửi báo cáo đã duyệt đúng phiên bản và đích qua outbox. |

### Human-in-the-loop reporting

```mermaid
flowchart LR
    A["Manual request / configured schedule"] --> B["SQL evidence"]
    B --> C["Report draft"]
    C --> D{"Staff approval"}
    D -->|Approve| E["Version + digest + destination"]
    D -->|Reject / revise| C
    E --> F["Delivery outbox"]
    F --> G["n8n delivery"]
    G --> H["Private Telegram"]
```

Các báo cáo được tạo nháp trước, gắn actor, version và destination digest. Checkpoint delivery giúp tránh gửi trùng; trạng thái không xác định cần đối soát, không retry mù. Telegram thật đã được chủ dự án xác nhận sau phê duyệt, receipt độc lập chưa được đối chiếu.

Bốn lịch được thiết kế theo múi giờ Asia/Ho_Chi_Minh:

| Giờ | Tác vụ |
|---|---|
| 08:00 | Inventory snapshot |
| 12:00 | System Health |
| 18:00 | Sales report draft |
| 21:00 | AI Operations report draft |

Schedule trong Git mặc định tắt. Bản nháp đã staged, nhưng chưa có bằng chứng đủ về publish và thực thi theo giờ. [Thiết kế schedule](docs/SCHEDULE_AUTOMATION_V4.md).

## Ứng dụng nghiệp vụ

### Inventory & Order Management

Luồng nghiệp vụ kho sử dụng PO, duyệt, nhận hàng, lot, ledger và reservation. Giá bán phải được duyệt; hàng khả dụng phụ thuộc tồn, reservation và trạng thái lô. Các giao dịch nghiệp vụ trên LIVE thuộc phạm vi portfolio mô phỏng.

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

![Inventory Management](docs/images/05-inventory-management.webp)

*Bảng tồn kho theo SKU — tồn trong kho, đang giữ, khả dụng và điều kiện bán.*

### System Monitoring & Browser QA

Hệ thống lưu execution, revision và các trạng thái PASS/FAIL/BLOCKED. Worker chạy kịch bản Playwright/Edge cố định; các kiểm tra LIVE chỉ đọc chặn nghiệp vụ tạo đơn. Kết quả hỗ trợ người vận hành phân tích sự cố, không tự sửa production.

![System Monitoring](docs/images/15-system-monitoring.webp)

*Giám sát các dịch vụ PostgreSQL, FastAPI, n8n và cấu hình tích hợp tại thời điểm chụp.*

![Browser QA & Incident](docs/images/14-browser-qa.webp)

*Lịch sử Browser QA — trạng thái tổng BLOCKED phản ánh ngoại lệ COD ngoài phạm vi; execution #48 đạt 8/8 kiểm tra read-only, 0 FAIL theo log nghiệm thu.*

Toàn bộ 9 ảnh LIVE trong README được ghi nhận ngày 13/12/2026 theo [checkpoint ảnh](docs/PROGRESS.md). Các ảnh thể hiện trạng thái tại thời điểm chụp, không phải telemetry realtime.

## Technology Stack

| Tầng | Công nghệ | Vai trò |
|---|---|---|
| Data Engineering | Python, SQL, requests, openpyxl | Ingestion, chuẩn hóa, snapshot và kiểm tra dữ liệu. |
| Data Platform | PostgreSQL 16, psycopg | Lưu trữ, transaction, ledger và analytics. |
| Backend | FastAPI, Pydantic, HTTPX | API, schema validation, nghiệp vụ và tích hợp. |
| Analytics | NumPy, scikit-learn, SQL | KPI, phân tích dữ liệu, segmentation và forecast. |
| AI / Retrieval | multilingual-e5-small, ONNX Runtime, NumPy, Groq/Gemini | Hybrid retrieval và LLM hỗ trợ tác vụ. |
| Frontend | React, TypeScript, Vite, Tailwind CSS, ECharts | Storefront, backoffice và dashboard. |
| Automation | n8n, OpenClaw, Windows worker, Telegram | Orchestration, bounded tools và delivery. |
| QA / Runtime | pytest, Node.js tests, Playwright/Edge, Docker Compose, GitHub Actions | Kiểm thử, môi trường local và CI. |

## Testing & Validation

Kết quả mục tiêu V4 theo log chủ máy ngày 12/12/2026:

| Kiểm tra | Kết quả |
|---|---|
| Python targeted regression | **31/31 PASS** · 2,29 giây |
| Node.js contract tests | **9/9 PASS** · 135,4 ms |
| TypeScript | **PASS** · `tsc --noEmit` |
| Browser QA LIVE | **8/8 PASS trong scope read-only**, 0 FAIL |
| Checkout COD | BLOCKED theo policy LIVE chỉ đọc |
| n8n reporting #45 | Tạo 3 report drafts |
| LLM routing #47 | Groq chọn đúng Browser QA |
| Browser QA #48 | OpenClaw và n8n QA scope PASS |
| Telegram delivery | Chủ dự án xác nhận nhận tin sau duyệt; receipt chưa đối chiếu |

Các test contract bao gồm task routing, approval/delivery, tool schema, workflow identity và schedule reporting. Kết quả không thay thế full PostgreSQL regression V4 hoặc kiểm thử production. [Bằng chứng và runbook nghiệm thu](docs/RELEASE_V4.md).

## Security & Limitations

- Authentication, RBAC và ownership được kiểm tra tại backend; token operations tách khỏi staff/service.
- LLM chỉ đề xuất trong allowlist; xác nhận của staff và approval theo phiên bản/đích trước tác vụ liên quan.
- Không commit secret, token, session, credential hoặc dữ liệu khách hàng. Runtime loopback phục vụ local portfolio.
- Không khẳng định doanh thu, ROI, SLA hoặc năng lực production từ dữ liệu seed hay một lượt kiểm thử.
- Giới hạn hiện tại: phụ thuộc máy chạy và provider; chưa nghiệm thu full PostgreSQL regression V4, Gemini fallback thực, schedule theo giờ và receipt delivery độc lập. Checkout mutation nằm ngoài phạm vi QA LIVE.

Trạng thái kỹ thuật: **V4 Release Candidate**, đủ minh họa các tính năng đã nghiệm thu trong phạm vi nêu trên.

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
  images/           Ảnh LIVE đã đưa vào README
compose*.yaml       Cấu hình local runtime
```

Các nhóm schema và bảng chi tiết xem tại [Data Model](docs/DATA_MODEL.md) và [SQL migrations](sql/).

## Getting Started

Các bước dưới dành cho **máy mới**, không chạy lại trên LIVE đang hoạt động. Cần Windows/PowerShell, Docker Desktop, Python 3.12, Node.js/npm và các cổng loopback còn trống. OpenClaw, model ONNX, dữ liệu nguồn và credential provider là cấu hình bổ sung; checkout mới không tự có catalog hoặc dữ liệu historical.

```powershell
git clone https://github.com/taiiswibu/retailops-ai.git
Set-Location retailops-ai
git switch feature/live-only
Copy-Item .env.example .env
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix frontend
```

Chỉ tạo `.env` khi chưa có; đặt credential local riêng theo `.env.example`, đặc biệt PostgreSQL password và n8n encryption key. Không commit `.env`, chia sẻ key hoặc thay key/volume đã tồn tại. Xem cấu hình tùy chọn trong `.env.example`. Khởi động stack và frontend trong terminal riêng:

```powershell
docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml up -d --build --wait db automation-api n8n
npm.cmd run build --prefix frontend
npm.cmd run preview --prefix frontend
```

API container chạy migrations khi khởi động. Tạo admin đầu tiên chỉ trên database mới theo [hướng dẫn staff](docs/STAFF_AUTHENTICATION.md); không có mật khẩu mặc định. Cấu hình OpenClaw và workflow/credential n8n cần thêm các bước trong [runbook V4](docs/RELEASE_V4.md); không tự publish schedule. Các launcher `start.ps1`, `status.ps1`, `stop.ps1` là file cá nhân không nằm trong Git.

| Dịch vụ | Địa chỉ local |
|---|---|
| Storefront / Admin | [Storefront](http://127.0.0.1:4173/#/store) · [Admin](http://127.0.0.1:4173/#/admin) |
| API | http://127.0.0.1:8000/docs |
| PostgreSQL | `127.0.0.1:55432` |
| n8n | http://127.0.0.1:5678 |
| OpenClaw readiness | http://127.0.0.1:18789/readyz khi gateway được cấu hình và chạy |

Dừng frontend bằng `Ctrl+C` trong terminal của nó; dừng Compose bằng `docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml stop`. Dừng worker/gateway theo runbook nếu đã khởi động riêng. Lệnh stop giữ dữ liệu và volume.

## Author

**Võ Văn Tài** — Data Engineering & AI Engineering  
GitHub: [taiiswibu](https://github.com/taiiswibu)

[License](LICENSE)
