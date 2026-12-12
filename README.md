# RetailOps AI V4

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-087EA4?logo=react&logoColor=white) ![n8n](https://img.shields.io/badge/n8n-Automation-EA4B71?logo=n8n&logoColor=white)

**Nền tảng quản trị bán lẻ và thương mại điện tử local-first**, kết hợp data engineering, phân tích và AI hỗ trợ vận hành. Dự án cá nhân của Võ Văn Tài dành cho portfolio Data Engineering & AI Engineering.

> **PORTFOLIO · MÔ PHỎNG** — LIVE là phiên bản chính thức của portfolio, không phải siêu thị kinh doanh thật. Giá, giá vốn, nhà cung cấp, tồn, chứng từ và đơn hàng có thể là dữ liệu mô phỏng; không thực hiện thanh toán hay giao hàng thật. Trong lô portfolio, 98 giá đã duyệt có nguồn và 20 giá giả định được phân biệt bằng provenance. Các con số là checkpoint, không phải trạng thái realtime.

[Kiến trúc chi tiết](docs/ARCHITECTURE.md) · [Nghiệm thu V4](docs/RELEASE_V4.md) · [Tiến độ và evidence](docs/PROGRESS.md) · [Yêu cầu nghiệp vụ](docs/BUSINESS_REQUIREMENTS.md)

## Mục lục

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Data Engineering Pipeline](#data-engineering-pipeline)
- [AI Engineering](#ai-engineering)
- [Workflow Automation](#workflow-automation)
- [Technology Stack](#technology-stack)
- [Application Screenshots](#application-screenshots)
- [Database & Repository Structure](#database--repository-structure)
- [Getting Started](#getting-started)
- [Testing & Validation](#testing--validation)
- [Security & Limitations](#security--limitations)
- [Author](#author)

## Project Overview

RetailOps AI mô hình hóa bài toán đưa catalog, tồn kho, đơn hàng và dữ liệu lịch sử vào cùng một hệ thống có thể truy vết. Storefront phục vụ người mua; Admin Portal phục vụ nhân viên quản lý catalog, kho, đơn hàng và báo cáo. Dashboard trình bày kết quả tính bằng SQL/Python; các trợ lý AI hỗ trợ tìm sản phẩm và đề xuất tác vụ trong phạm vi được kiểm soát. Đây là mô hình kỹ thuật cho portfolio, không chứng minh hiệu quả kinh doanh thực tế.

## Key Features

| Chức năng | Vai trò |
|---|---|
| E-commerce Storefront | Tìm sản phẩm, xem chi tiết, giỏ hàng và lịch sử đơn theo tài khoản. |
| Admin Portal | Quản trị catalog, nhân viên, khách hàng và dữ liệu nghiệp vụ theo vai trò. |
| Inventory & Order Management | PO, nhận hàng, lô, ledger, giữ tồn, kiểm kê và xử lý đơn mô phỏng. |
| Data Analytics Dashboard | KPI, phân tích sản phẩm, RFM và forecast trên nguồn phù hợp. |
| Shopping Assistant | Hybrid RAG truy xuất thông tin sản phẩm, giá và tồn hiện hành. |
| Admin Copilot | Groq/Gemini đề xuất tác vụ giới hạn; có fallback theo quy tắc. |
| OpenClaw Tool Calling | Worker gọi các công cụ trong allowlist, không cấp shell hoặc SQL tùy ý. |
| n8n Workflow Automation | Một Master điều phối báo cáo, health và Browser QA. |
| Human-in-the-loop Approval Center | Duyệt báo cáo theo actor, phiên bản và đích trước delivery. |
| Telegram Notification | Gửi báo cáo đã duyệt qua luồng delivery; không tự gửi khi chưa duyệt. |
| Browser QA & Incident Management | Kiểm tra trình duyệt theo phạm vi và lưu kết quả/evidence để xử lý sự cố. |

## System Architecture

```mermaid
flowchart LR
  Sources["Data sources: catalog / UCI historical"] --> ETL["Ingestion: Python + SQL"]
  ETL --> DB[("PostgreSQL: historical / retail / automation")]
  UI["React: Storefront + Admin"] --> API["FastAPI modular monolith"]
  API --> DB
  DB --> Analytics["SQL / Python analytics"]
  Analytics --> API
  API --> RAG["Hybrid RAG: lexical + E5 ONNX + RRF"]
  RAG --> DB
  RAG -.-> LLM["Groq / Gemini"]
  UI --> Copilot["Admin Copilot: task proposal"]
  Copilot -.-> LLM
  Copilot --> Confirm["Staff confirmation"]
  Confirm --> Worker["Windows worker"]
  Worker --> OC["OpenClaw: allowlisted tools"]
  OC --> API
  OC --> Master["n8n Master Workflow"]
  Master --> API
  Master --> QA["Browser QA: Playwright / Edge"]
  API --> Approval["Approval Center"]
  Approval --> Outbox["Delivery outbox"]
  Outbox --> Master
  Master --> Telegram["Telegram: approved delivery"]
```

Nguồn catalog và historical đi qua ingestion vào PostgreSQL. FastAPI sở hữu hợp đồng nghiệp vụ và truy cập dữ liệu; React hiển thị storefront, quản trị và analytics. AI truy xuất có giới hạn, trong khi OpenClaw và n8n điều phối các tác vụ được phép. Hệ thống dùng một runtime LIVE và không yêu cầu vector database riêng. Sơ đồ thể hiện các đường tích hợp, không khẳng định mọi nhánh đã được nghiệm thu end-to-end.

## Data Engineering Pipeline

1. **Data source & ingestion:** nguồn catalog có provenance và UCI Online Retail II cho historical; Python/SQL thu thập, chuẩn hóa và nạp dữ liệu theo snapshot.
2. **Data quality:** kiểm tra dữ liệu và provenance, giữ dòng trùng hợp lệ, hoàn/hủy và null semantics; giá tham chiếu không tự trở thành giá bán đã duyệt.
3. **Storage:** PostgreSQL tách schema historical, catalog, retail, identity và automation. Transaction, ledger và idempotency hỗ trợ truy vết thay đổi nghiệp vụ.
4. **Historical analytics:** dữ liệu UCI dùng GBP, phục vụ sales, RFM, segmentation và forecast; không dùng làm giá bán VND hay doanh thu cửa hàng.
5. **Retail operational data:** catalog, giá, PO, receipt, lot, tồn và đơn hàng portfolio gắn nhãn mô phỏng. Tồn và giá hiện hành được đọc từ hệ thống, không suy diễn từ historical.
6. **Provenance & BI:** snapshot, SHA, sheet và row khi áp dụng giúp truy nguồn; SQL/Python tính chỉ số cho dashboard. Xem [data model](docs/DATA_MODEL.md) và [kiến trúc](docs/ARCHITECTURE.md).

## AI Engineering

**Shopping Assistant** kết hợp lexical search với embedding multilingual E5 chạy qua ONNX; cosine similarity xếp hạng vector và Reciprocal Rank Fusion (RRF) kết hợp các danh sách kết quả. Trợ lý truy xuất catalog và đọc giá/tồn hiện hành từ PostgreSQL, có local fast path và giới hạn quota. Câu trả lời phụ thuộc dữ liệu và nguồn hiện có; không được coi là xác nhận tồn hay giao dịch thật.

**Admin Copilot** dùng Groq/Gemini để phân loại yêu cầu thành một tác vụ trong allowlist, với fallback quy tắc khi cần. Nhân viên xác nhận phạm vi, worker gọi OpenClaw tool, rồi n8n Master điều phối công việc phù hợp. LLM không có quyền shell, SQL tùy ý, deploy, tự ghi kho/đơn hoặc trực tiếp gửi Telegram. Provider và free-tier gate có giới hạn; một lần gọi thành công không chứng minh SLA hay fallback đã được nghiệm thu. Chi tiết: [Shopping Assistant](docs/SHOPPING_ASSISTANT.md), [Release V4](docs/RELEASE_V4.md).

## Workflow Automation

Master `RetailOpsDay3Master` kết nối các nhánh Sales, Admin/Inventory và AI Operations để tạo báo cáo nháp; Browser QA chạy qua worker cố định và ghi evidence. Approval Center gắn quyết định với actor, revision và đích; outbox hỗ trợ delivery có kiểm soát và retry/idempotency. Telegram chỉ gửi theo luồng đã duyệt.

Bốn schedule đề xuất theo Asia/Ho_Chi_Minh: **08:00** stock snapshot, **12:00** health, **18:00** Sales và **21:00** AI Ops. Theo checkpoint, các node đã staged và cấu hình trong Git mặc định tắt; chưa có bằng chứng độc lập về publish hoặc execution theo giờ. Không tự bật lịch. [Chi tiết schedule](docs/SCHEDULE_AUTOMATION_V4.md).

## Technology Stack

| Tầng | Công nghệ và vai trò |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, ECharts: giao diện và biểu đồ. |
| Backend & data | Python 3.12, FastAPI, Pydantic, PostgreSQL 16, SQL, psycopg: API, transaction và phân tích. |
| Ingestion & analytics | requests, openpyxl, NumPy, scikit-learn: thu thập, xử lý và phân tích dữ liệu. |
| AI | multilingual-e5-small, ONNX Runtime, NumPy, Groq/Gemini: retrieval và LLM tùy cấu hình. |
| Automation | n8n, OpenClaw, Windows worker: orchestration và tool calling giới hạn. |
| Kiểm thử & vận hành | pytest, Node.js contract tests, Playwright/Edge, Docker Compose, GitHub Actions. |

## Application Screenshots

Ảnh chụp từ hệ thống LIVE ngày 13/12/2026. Số liệu nghiệp vụ trong ảnh thuộc **PORTFOLIO · MÔ PHỎNG** và phản ánh thời điểm chụp.

![Storefront RetailOps AI trên LIVE](docs/images/01-storefront.webp)

*Storefront — danh mục, tìm kiếm và lọc sản phẩm.*

<details>
<summary>Shopping Assistant và quản trị</summary>

![Giao diện Shopping Assistant](docs/images/03-shopping-assistant.webp)

*Shopping Assistant — giao diện và các gợi ý truy vấn có sẵn.*

![Dashboard quản trị](docs/images/04-admin-dashboard.webp)

*Admin Dashboard — tình hình đơn hàng, catalog và cảnh báo kho.*

![Bảng tồn kho theo SKU](docs/images/05-inventory-management.webp)

*Inventory Management — tồn trong kho, đang giữ, khả dụng và đủ điều kiện bán theo SKU.*

![Giao diện Admin Copilot](docs/images/07-admin-copilot.webp)

*Admin Copilot — các tác vụ trong phạm vi hỗ trợ và bước xác nhận trước khi chạy.*

</details>

<details>
<summary>Automation, QA và giám sát</summary>

![Canvas của n8n Master Workflow](docs/images/09-n8n-master-workflow.webp)

*n8n Master — tổng quan canvas điều phối các nhánh nghiệp vụ. Ảnh cho thấy bản đang mở trong editor.*

![Tổng quan hoạt động OpenClaw Gateway](docs/images/11-openclaw-gateway.webp)

*OpenClaw Gateway — biểu đồ hoạt động và trạng thái kết nối trong phiên đang mở. Ảnh chỉ lấy phần tổng quan.*

![Lịch sử Browser QA trên LIVE](docs/images/14-browser-qa.webp)

*Browser QA — kết quả đã lưu của lượt 23:19 ngày 12/12/2026. Giao diện hiển thị trạng thái tổng `BLOCKED`, cùng các kiểm tra riêng lẻ `PASS`. Bảng Testing & Validation ghi phạm vi read-only và ngoại lệ COD.*

![Bảng trạng thái dịch vụ LIVE](docs/images/15-system-monitoring.webp)

*System Monitoring — trạng thái PostgreSQL, FastAPI, n8n và cấu hình tích hợp tại thời điểm chụp.*

</details>

Trạng thái giao diện Telegram có trong ảnh giám sát. Delivery receipt vẫn cần đối chiếu riêng trong Approval Center.

## Database & Repository Structure

| Schema | Nội dung chính |
|---|---|
| `historical` | Snapshot và giao dịch lịch sử GBP. |
| `open_catalog` | Nguồn và dữ liệu catalog tham chiếu. |
| `retail` | Catalog, giá, kho, PO, đơn và nghiệp vụ retail. |
| `auth` | Nhân viên, session và audit. |
| `automation` | Tác vụ, báo cáo, approval và delivery. |
| `sandbox` | Dữ liệu commerce cách ly phục vụ kiểm thử/lịch sử; không phải runtime LIVE thứ hai. |

```text
retailops/        Python API, ingestion, analytics, commerce, AI và automation
frontend/         React Storefront và Admin Portal
sql/              Schema và migrations
workflows/        Định nghĩa n8n Master và workflow lịch sử
openclaw/         Plugin và tool contracts
qa/               Browser QA và Node contract tests
tests/            Python tests
docs/             Kiến trúc, runbook và evidence
compose*.yaml     Cấu hình dịch vụ local
```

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

## Testing & Validation

Các kết quả sau được ghi theo log chủ máy ngày 12/12/2026; đây là kiểm thử mục tiêu V4, không phải full PostgreSQL regression của V4:

| Phạm vi | Kết quả / evidence |
|---|---|
| Python | 31/31 pytest PASS trong bốn file contract mục tiêu. |
| Node.js | 9/9 contract tests PASS. |
| TypeScript | `tsc --noEmit` PASS. |
| LIVE Browser QA | Execution #48: 8/8 PASS trong phạm vi read-only, 0 FAIL; checkout COD **BLOCKED** theo policy. |
| Reporting | n8n execution #45 tạo ba report nháp. |
| LLM / QA | Groq chọn Browser QA ở execution #47; execution #48 là retest QA. |
| Telegram | Chủ dự án xác nhận đã nhận tin thật sau phê duyệt; message ID/outbox receipt chưa được đối chiếu độc lập. |

Lệnh và giới hạn chi tiết: [Release V4](docs/RELEASE_V4.md). Chưa có evidence schedule đã publish/chạy theo giờ hoặc full regression PostgreSQL V4; trạng thái là **release candidate**, chưa phải release final.

## Security & Limitations

- **Authentication & authorization:** session nhân viên, vai trò Admin/Manager và service credential được kiểm tra ở backend; session khách tách theo chủ sở hữu. Xem [staff authentication](docs/STAFF_AUTHENTICATION.md).
- **Human-in-the-loop:** duyệt báo cáo theo actor, artifact/version và đích; LLM chỉ đề xuất tác vụ giới hạn.
- **Secrets:** giữ `.env`, session, provider key, token và n8n encryption key ngoài Git; loopback HTTP chỉ dành cho môi trường local.
- **Idempotency & audit:** ledger, actor, revision và outbox hỗ trợ truy vết và tránh xử lý trùng trong các luồng tương ứng; không suy rộng thành bảo đảm cho mọi hệ thống bên ngoài.
- **Giới hạn:** runtime phụ thuộc máy, Docker và kết nối provider; chưa có chứng nhận production, MFA hoặc bằng chứng SLA. Dữ liệu nghiệp vụ là **PORTFOLIO · MÔ PHỎNG**. Checkout COD mutation, lịch theo giờ, receipt delivery và Gemini fallback thật còn thiếu bằng chứng trong phạm vi V4.

## Author

**Võ Văn Tài** · [GitHub: taiiswibu](https://github.com/taiiswibu) · Data Engineering & AI Engineering

[License](LICENSE)
