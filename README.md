# Defect Management System

## 1. Project Overview

Defect Management System is a FastAPI backend with a Next.js frontend for tracking vessel equipment defects during a guarantee or warranty workflow. It is built for administrators, guarantee department users, overseeing teams, and vendors who need to register vessels and equipment, report defects, assign work to vendors, update defect status, and preserve an audit history of defect activity.

Key value propositions:

- Role-based access control for Admin, GuaranteeDept, OverseeingTeam, and Vendor users, with object-level (per-organisation / per-vendor) authorization on every read.
- Vessel, vendor, equipment, and defect management through REST APIs and a role-aware web UI.
- A defect lifecycle state machine with per-role transitions and a full audit history.
- JWT-based authentication with access and refresh tokens, login rate limiting, and bcrypt password hashing.
- OCR + LLM defect ingestion from PDFs, emails, and forms, with prompt-injection hardening, a hallucination (grounding) check, computed confidence, and mandatory human review.
- Natural-language querying: an LLM maps questions to allow-listed, permission-scoped query tools (no model-written SQL), exposed both as a REST endpoint and as an MCP server.
- An automated pytest suite and CI security gates that fail the build.

## 2. Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Table of Contents](#2-table-of-contents)
- [3. High-Level Architecture](#3-high-level-architecture)
- [4. Repository Structure](#4-repository-structure)
- [5. Core Functionality](#5-core-functionality)
- [6. Data Pipelines & Data Flow](#6-data-pipelines--data-flow)
- [7. API & Interface Reference](#7-api--interface-reference)
- [8. Configuration & Environment Variables](#8-configuration--environment-variables)
- [9. Local Development Setup](#9-local-development-setup)
- [10. Testing Strategy](#10-testing-strategy)
- [11. DevSecOps Pipeline](#11-devsecops-pipeline)
- [12. Infrastructure & IaC](#12-infrastructure--iac)
- [13. Observability](#13-observability)
- [14. Security & Compliance](#14-security--compliance)

## 3. High-Level Architecture

The project is a containerized monolithic REST API with a separate Next.js frontend. FastAPI exposes the HTTP interface, Pydantic schemas validate request and response payloads, SQLAlchemy models map domain entities to PostgreSQL tables, and a local Ollama instance provides the LLM for document extraction and natural-language querying. The frontend talks to the API only through its own server-side proxy (backend-for-frontend), which keeps JWTs in httpOnly cookies.

```mermaid
flowchart TD
    Browser["Browser (Next.js UI)"] -->|same-origin, httpOnly cookies| BFF["Next.js BFF proxy /api/backend"]
    BFF -->|HTTP + Bearer JWT| FastAPI["FastAPI application"]
    MCPClient["MCP client (Claude Desktop / Code)"] -->|stdio| MCP["app/mcp_server.py"]
    FastAPI --> Routers["app/api routers"]
    Routers --> Auth["app/core auth, RBAC, object-level access"]
    Routers --> Schemas["app/schemas Pydantic contracts"]
    Routers --> Services["app/services workflow, ingestion, query tools"]
    MCP --> Services
    Services --> Auth
    Services --> Models["app/models SQLAlchemy ORM"]
    Services --> Ollama["Ollama (local LLM)"]
    Models --> DB[("PostgreSQL defect_management")]
    FastAPI --> Seed["Startup seed: roles and optional bootstrap admin"]
    Seed --> DB
```

Layer mapping:

| Layer | Directories / files | Responsibility |
| --- | --- | --- |
| Frontend | `dnlmanage-frontend/` | Role-aware UI, BFF proxy, session cookies |
| Presentation / interface | `app/api/`, `app/main.py`, `app/mcp_server.py` | REST routes, MCP tools, middleware, error handling |
| Business logic | `app/services/` | Defect workflow, history logging, ingestion pipeline, query tools and assistant |
| Auth and security | `app/core/` | Config, JWT, password hashing, role checks, object-level access, rate limiting |
| Data access | `app/models/`, `app/db/` | SQLAlchemy models, engine/session management, seed data |
| Infrastructure | `Dockerfile`, `docker-compose.yml`, `.github/workflows/pipeline.yml` | Container build, local service orchestration, CI pipeline |

External systems and third-party services:

- PostgreSQL 16, provided by Docker Compose.
- Ollama (local LLM runtime; documents never leave the host), provided by Docker Compose.
- EasyOCR, Tesseract OCR, OpenCV, pypdf, and pdf2image/Poppler for document text extraction.
- pgAdmin 4 (opt-in Compose profile) for database inspection.
- GitHub Actions for CI: pytest, Bandit, pip-audit, Gitleaks, Trivy, Docker Scout, Safety, and OWASP ZAP.
- No third-party business APIs or cloud services are referenced in the source code.

## 4. Repository Structure

```text
.
├── .github/
│   └── workflows/
│       └── pipeline.yml          # GitHub Actions tests + DevSecOps pipeline
├── app/
│   ├── api/                      # FastAPI route modules (incl. ingestion, assistant)
│   ├── core/                     # Config, JWT auth, RBAC, object-level access, rate limiting
│   ├── db/                       # SQLAlchemy base, session, dependency, seed data
│   ├── models/                   # SQLAlchemy ORM table definitions
│   ├── schemas/                  # Pydantic request/response contracts
│   ├── services/                 # Workflow, history, query tools/assistant, ingestion pipeline
│   ├── init_db.py                # Manual table-creation helper
│   ├── main.py                   # FastAPI application entry point
│   └── mcp_server.py             # MCP server (stdio) exposing read-only query tools
├── dnlmanage-frontend/           # Next.js UI and BFF proxy
├── scripts/
│   └── seed_demo.py              # Demo data for local use (refuses to run in production)
├── tests/                        # pytest suite
├── .env.example                  # Documented environment variables (no real values)
├── Dockerfile                    # Backend container image (non-root)
├── docker-compose.yml            # PostgreSQL, Ollama, backend, optional pgAdmin
├── requirements.txt              # Core runtime dependencies
├── requirements-ocr.txt          # OCR stack for scanned PDFs (heavy; PyTorch)
└── requirements-dev.txt          # Test dependencies
```

Significant source directories:

- `app/api/`: Route handlers for authentication, users, vessels, vendors, equipment, defects, assignments, ingestion, and the query assistant.
- `app/core/access.py`: Scoped queries that enforce object-level authorization for the REST API, the assistant, and the MCP server alike.
- `app/services/defect_workflow.py`: Defect status state machine.
- `app/services/ingestion/`: PDF handling, OCR, LLM extraction, and orchestration.
- `app/services/query_tools.py` / `query_assistant.py`: Allow-listed read-only query tools and the LLM tool-calling assistant.
- `dnlmanage-frontend/`: Next.js application; see its README for the frontend security design.

## 5. Core Functionality

### Authentication and Authorization

Implemented in `app/api/auth.py`, `app/core/auth.py`, `app/core/security.py`, `app/core/access.py`, and `app/core/rate_limit.py`.

Users log in with email and password. Passwords are hashed with bcrypt (used directly; Passlib is unmaintained). Successful login returns an access token and a refresh token signed with PyJWT (algorithm pinned to HS256, required claims enforced). Tokens carry only the user id; role and organisation are re-read from the database on every request, so role changes and deletions take effect immediately. Protected endpoints use HTTP Bearer authentication and role checks through `get_current_user()` and `required_roles()`; unknown role names in `required_roles()` fail at import time.

Object-level authorization: every defect, vessel, and equipment read goes through scoped queries in `app/core/access.py`. GuaranteeDept sees all records, OverseeingTeam sees records for vessels of its own organisation, Vendor users see only defects assigned to their vendor company, and any other role is denied. Records outside the caller's scope return `404`, so IDs cannot be enumerated.

Login is rate-limited per account and per IP, and response timing is the same whether or not the email exists.

Visible limitations:

- The login rate limiter is in-process; use a shared store (e.g. Redis) when running multiple workers or replicas.
- There is no token revocation list; refresh tokens stay valid until expiry unless the user is deleted.
- No secrets manager integration; `SECRET_KEY` comes from the environment (the app refuses to start if it is missing or shorter than 32 characters).

### User and Role Management

Implemented in `app/api/user.py`, `app/models/user.py`, `app/models/role.py`, `app/schemas/user.py`, and `app/db/seed.py`.

The application seeds four roles: `Admin`, `GuaranteeDept`, `OverseeingTeam`, and `Vendor`. A bootstrap admin is created only when `ADMIN_EMAIL` and `ADMIN_PASSWORD` are set; there are no hard-coded credentials. Admin users can list, create, retrieve, update, and delete users, and list roles. Passwords must be 12–72 bytes and contain at least three character classes. Users with the `Vendor` role must be linked to a vendor company (`vendor_id`); other roles may not be. Admins cannot change their own role or delete themselves.

### Vessel Management

Implemented in `app/api/vessel.py`, `app/models/vessel.py`, and `app/schemas/vessel.py`.

Guarantee department users can create vessels. Guarantee department users can view all vessels; overseeing teams can view vessels for their own organisation (list and detail). Vessel creation validates that the guarantee period date is not before the delivery date.

Visible limitations:

- `create_vessel()` does not set the `name` column even though `models.vessel.Vessel` defines it; `series_name` is used as the display name.

### Vendor Management

Implemented in `app/api/vendor.py`, `app/models/vendor.py`, and `app/schemas/vendor.py`.

Admin and guarantee department users can create and update vendor master records. Admin, guarantee department, and overseeing team users can read vendor records. Admin users can delete vendors. Vendor login accounts are `User` rows with role `Vendor` linked to a vendor master record through `users.vendor_id`, so equipment, assignments, and vendor users all reference the same vendor company.

Visible limitations:

- `created_at` exists on the vendor model but is not set during vendor creation.

### Equipment Management

Implemented in `app/api/equipment.py`, `app/models/equipment.py`, `app/models/equipment_master.py`, and `app/schemas/equipment.py`.

Equipment is split into equipment types (`equipment_master`) and installed equipment instances (`equipment`). Admin and guarantee department users can create equipment types; guarantee department users can create equipment records. Equipment records link a vessel, a vendor master record, an equipment type, and a serial number. Equipment lists are scoped to the overseeing team's organisation.

### Defect Management

Implemented in `app/api/defect.py`, `app/models/defect.py`, `app/schemas/defect.py`, `app/services/defect_workflow.py`, and `app/services/history_logger.py`.

Overseeing team users create defects against equipment on vessels in their organisation. Defects start with status `OPEN`. Defect reads are role-scoped as described above. Status values are an enum, and every status change must be a valid transition performed by the right role:

| From | To | Role |
| --- | --- | --- |
| `OPEN` | `ASSIGNED` | GuaranteeDept, only via `POST /assignments/` |
| `ASSIGNED` | `IN_PROGRESS` | Vendor (assigned company only) |
| `IN_PROGRESS` | `RESOLVED` | Vendor (assigned company only) |
| `RESOLVED` | `ACCEPTED` or `REJECTED` | GuaranteeDept |
| `REJECTED` | `IN_PROGRESS` | Vendor (assigned company only) |
| `ACCEPTED` | `CLOSED` | GuaranteeDept |

Invalid transitions return `409`; a valid transition by the wrong role returns `403`.

Visible limitations:

- `cost_to_shipyard` and `date_of_liquidation` exist in the model and are returned in responses but cannot yet be set through the API.

### Vendor Assignment and History

Implemented in `app/api/defect_assignment.py`, `app/models/vendor_assignment.py`, `app/models/defect_history.py`, `app/schemas/defect_assignment.py`, `app/schemas/defect_history.py`, and `app/services/history_logger.py`.

Guarantee department users assign an `OPEN` defect to a vendor company. Assignment locks the defect row, changes the defect status to `ASSIGNED`, records `vessel_id` and `assignment_date`, and logs both vendor assignment and status update history events. A unique constraint on `vendor_assignment.defect_id` prevents double assignment.

Visible limitations:

- `VendorAssignment.status` is defined in the model but not set; the defect's own status is the source of truth.

### Defect Ingestion (OCR + LLM)

Implemented in `app/api/ingestion.py`, `app/schemas/ingestion.py`, and `app/services/ingestion/`.

Overseeing team and guarantee department users can submit a defect report as a PDF upload, an email (subject, body, optional base64 PDF attachments), or a structured form. Digital PDFs are read with `pypdf`; scanned PDFs are rasterised and read with EasyOCR, falling back to Tesseract when confidence is low. A local Ollama model (`llama3.1:8b` by default) extracts a structured guarantee-defect report.

AI safeguards:

- **Prompt-injection hardening:** the document is fenced as untrusted data, fence tags inside it are neutralised, and the system prompt forbids following instructions inside the document.
- **Constrained output:** decoding is constrained to the `DefectExtraction` JSON schema, then validated with Pydantic. Values are sanitised (scalars coerced to strings, control characters stripped, lengths capped).
- **Grounding check:** every extracted value must appear in the source text; values that don't are dropped as likely hallucinations and reported in `warnings`.
- **Computed confidence:** 40% text-extraction quality plus 60% coverage of key fields, minus a penalty per dropped field. The model's self-reported confidence is never used.
- **Human in the loop:** results are drafts with status `success`, `needs_review`, or `failed`. Nothing is persisted; in the UI the user reviews the fields, links the vessel and equipment, and then creates the defect.
- **Resource limits:** upload size, page count, page pixel area, attachment count, OCR timeout, and concurrent jobs are bounded; magic bytes are checked; blocking work runs off the event loop.

### Natural-Language Query Assistant and MCP Server

Implemented in `app/services/query_tools.py`, `app/services/query_assistant.py`, `app/api/assistant.py`, and `app/mcp_server.py`.

Five read-only tools are available: `list_defects`, `get_defect`, `defect_stats`, `list_vessels`, and `expiring_guarantees`. Each is a fixed ORM query with a strict argument schema (`extra="forbid"`, bounded limits, escaped `LIKE` wildcards) that starts from the caller's scoped query, so it can only return what that user could see through REST.

- `POST /assistant/query`: an LLM with tool calling maps the question to exactly one allow-listed tool call. Arguments are validated, the tool runs with the caller's permissions, and the structured result is returned as is. The model never writes SQL and never paraphrases numbers.
- `python -m app.mcp_server`: exposes the same tools to MCP clients over stdio, annotated as read-only. The server acts as the user who owns `D448_API_TOKEN`, re-verifying the token on every call.

> This replaces the natural-language-to-SQL approach drafted on `feature/mcp-server` (LLM-generated SQL behind a keyword guard, no per-user authorization). That branch has not been merged.

### Web Frontend

Implemented in `dnlmanage-frontend/` (Next.js 16, React 19, Tailwind 4).

Role-aware pages: dashboard, defects list and detail (workflow actions, vendor assignment, history timeline), AI-assisted defect reporting with review, vessels, equipment, vendors, user administration, and the AI assistant. The browser never sees JWTs: login sets httpOnly `SameSite=Strict` cookies, and the BFF proxy adds the bearer token server-side, refreshes expired access tokens, checks `Origin` on mutating requests, and only proxies an allow-list of API areas.

## 6. Data Pipelines & Data Flow

No batch, streaming, ETL, ELT, queue-based, or event-driven data pipelines are implemented. Data flow is synchronous request/response REST traffic backed by PostgreSQL, plus on-demand document ingestion and LLM calls.

Primary application data flow:

```mermaid
flowchart LR
    Login["POST /auth/login"] --> Token["Access + refresh token"]
    Token --> CreateDefect["POST /defects/"]
    CreateDefect --> Validate["Vessel, equipment, organisation validation"]
    Validate --> Defect[("defect table")]
    CreateDefect --> History1[("defect_history CREATED")]
    Token --> Assign["POST /assignments/"]
    Assign --> Assignment[("vendor_assignment table")]
    Assign --> StatusAssigned["defect.status = ASSIGNED"]
    Assign --> History2[("defect_history VENDOR_ASSIGNED / STATUS_UPDATE")]
    Token --> UpdateStatus["PATCH /defects/{id}/status"]
    UpdateStatus --> Workflow{"Valid transition for role?"}
    Workflow -->|Yes| StatusChange[("defect table")]
    Workflow -->|Yes| History3[("defect_history STATUS_UPDATE")]
    Workflow -->|No| Reject["409 / 403"]
```

Ingestion pipeline:

| Pipeline | Source | Transformations | Sink | Trigger | Limits |
| --- | --- | --- | --- | --- | --- |
| PDF defect ingestion | Uploaded PDF | `pypdf` text extraction; scanned PDFs via `pdf2image` + EasyOCR / Tesseract; Ollama extraction; grounding check; confidence | Draft returned to caller for human review; no database write | `POST /ingestion/pdf` | `MAX_UPLOAD_MB`, `MAX_PDF_PAGES`, page pixel area, `OCR_TIMEOUT_S`, `MAX_CONCURRENT_INGESTIONS` |
| Email defect ingestion | Subject, body, base64 PDF attachments | Attachments as above; combined text through Ollama extraction | Draft for review | `POST /ingestion/email` | `MAX_EMAIL_ATTACHMENTS`, per-attachment size |
| Form defect ingestion | Structured JSON payload | Schema validation only (no OCR/LLM) | Validated draft | `POST /ingestion/form` | Field length limits |

```mermaid
flowchart LR
    Upload["POST /ingestion/pdf"] --> Checks["Size, magic bytes, page count, encryption"]
    Checks --> Digital["pypdf text extraction"]
    Digital --> Meaningful{"Meaningful text?"}
    Meaningful -->|Yes| RawText["Raw text + confidence 1.0"]
    Meaningful -->|No| Images["pdf2image pages (bounded)"]
    Images --> OCR["EasyOCR"]
    OCR --> Confidence{"Confidence >= 0.6?"}
    Confidence -->|Yes| RawText
    Confidence -->|No| Tesseract["Tesseract fallback"]
    Tesseract --> RawText
    RawText --> Fence["Fence as untrusted document"]
    Fence --> LLM["Ollama, JSON-schema constrained"]
    LLM --> Validate["Pydantic validation + sanitising"]
    Validate --> Ground["Grounding check: drop values not in source"]
    Ground --> Score["Computed confidence"]
    Score --> Review["Draft for human review"]
```

Natural-language query flow (REST assistant and MCP):

```mermaid
flowchart LR
    Question["Question (UI / MCP client)"] --> Identify["Authenticate user"]
    Identify --> LLM["Ollama tool calling (assistant only)"]
    LLM --> Call["One tool call + arguments"]
    Call --> Allow{"Tool allow-listed and args valid?"}
    Allow -->|No| Reject["422 / tool error"]
    Allow -->|Yes| Scoped["Fixed ORM query from caller's scoped query"]
    Scoped --> Rows["Structured result (capped)"]
```

Data stores:

| Store | Technology | Schema highlights | Retention | Access patterns |
| --- | --- | --- | --- | --- |
| `defect_management` | PostgreSQL 16 | `users`, `role`, `vessel`, `vendor`, `equipment_master`, `equipment`, `defect`, `vendor_assignment`, `defect_history` | Not specified in code | Direct SQLAlchemy ORM reads/writes per API request |
| Docker volume `postgres_data` | Docker named volume | PostgreSQL data directory | Persists until volume removal | Local Compose database |
| Docker volume `ollama_data` | Docker named volume | Downloaded LLM models | Persists until volume removal | Local Ollama |
| Docker volume `pgadmin_data` | Docker named volume | pgAdmin state | Persists until volume removal | Optional pgAdmin |

Data contracts:

- Request and response contracts are enforced by Pydantic schemas in `app/schemas/`; request schemas reject unknown fields.
- `DefectExtraction` (`app/schemas/ingestion.py`) is both the LLM output schema and the ingestion response contract.
- Query tool argument schemas in `app/services/query_tools.py` double as the LLM tool definitions and MCP tool signatures.
- Database shape is enforced by SQLAlchemy models in `app/models/`. Tables are created with `create_all`; there are no migrations yet, so schema changes require recreating local databases.
- FastAPI generates OpenAPI documentation at runtime (disabled when `APP_ENV=production`).

## 7. API & Interface Reference

The public interface is a REST API served by FastAPI. When the application is running locally (not in production mode), generated docs are available at:

- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

All routes except `/health`, `/auth/login`, and `/auth/refresh` require a Bearer token. Collection endpoints accept `skip` and `limit` query parameters where noted.

### Health

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Liveness check |

Response:

```json
{ "status": "ok" }
```

### Auth

| Method | Path | Auth | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/auth/login` | No | `UserLogin` | Access and refresh token | `401` invalid credentials, `429` rate limited |
| `POST` | `/auth/refresh` | No | JSON body `{"refresh_token": "<jwt>"}` | New access token | `401` invalid token |
| `GET` | `/auth/me` | Any | None | Current user, role, organisation, vendor | `401` |

Login request:

```json
{
  "email": "admin@example.com",
  "password": "<password>"
}
```

Login response:

```json
{
  "access_token": "<jwt>",
  "refresh_token": "<jwt>",
  "token_type": "bearer"
}
```

### Users

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/users/?skip=0&limit=50` | Admin | None | List of `UserResponse` | `401`, `403` |
| `GET` | `/users/roles` | Admin | None | List of `{role_id, role_name}` | `401`, `403` |
| `POST` | `/users/` | Admin | `UserCreate` | `UserResponse` (`201`) | `400`, `401`, `403`, `404`, `422` |
| `GET` | `/users/{user_id}` | Admin | None | `UserResponse` | `401`, `403`, `404` |
| `PATCH` | `/users/{user_id}` | Admin | `UserUpdate` | `UserResponse` | `400`, `401`, `403`, `404`, `422` |
| `DELETE` | `/users/{user_id}` | Admin | None | Message | `400`, `401`, `403`, `404` |

Create user request (`vendor_id` is required for, and only allowed on, `Vendor` users):

```json
{
  "name": "Guarantee User",
  "email": "guarantee@example.com",
  "password": "<12+ chars, 3 character classes>",
  "role_id": 2,
  "organisation": "Shipyard A"
}
```

User response:

```json
{
  "user_id": 1,
  "name": "Admin",
  "email": "admin@example.com",
  "role_id": 1,
  "organisation": "SYSTEM",
  "vendor_id": null
}
```

### Vessels

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/vessels/` | GuaranteeDept | `VesselCreate` | `VesselResponse` (`201`) | `401`, `403`, `422` |
| `GET` | `/vessels/` | GuaranteeDept (all), OverseeingTeam (own organisation) | None | List of `VesselResponse` | `401`, `403` |
| `GET` | `/vessels/{vessel_id}` | GuaranteeDept, OverseeingTeam (own organisation) | None | `VesselResponse` | `401`, `403`, `404` |

Create vessel request:

```json
{
  "series_name": "Series A",
  "shipyard_yard_number": 1001,
  "delivery_date": "2026-01-15",
  "status": "DELIVERED",
  "date_till_guarantee_period": "2027-01-15",
  "organisation": "Shipyard A"
}
```

### Vendors

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/vendors/` | Admin, GuaranteeDept | `VendorCreate` | `VendorResponse` | `400`, `401`, `403`, `422` |
| `GET` | `/vendors/?skip=0&limit=10` | Admin, GuaranteeDept, OverseeingTeam | None | List of `VendorResponse` (`limit` 1–100) | `401`, `403` |
| `GET` | `/vendors/{vendor_id}` | Admin, GuaranteeDept, OverseeingTeam | None | `VendorResponse` | `401`, `403`, `404` |
| `PATCH` | `/vendors/{vendor_id}` | Admin, GuaranteeDept | `VendorUpdate` | Message | `400`, `401`, `403`, `404` |
| `DELETE` | `/vendors/{vendor_id}` | Admin | None | Message | `401`, `403`, `404`, `409` if still referenced |

Create vendor request:

```json
{
  "name": "Acme Marine",
  "email": "service@acme.example",
  "phone": "+1-555-0100",
  "address": "Dock 4"
}
```

### Equipment

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/equipment/types` | Admin, GuaranteeDept | `EquipmentTypeCreate` | `EquipmentTypeResponse` (`201`) | `401`, `403` |
| `GET` | `/equipment/types` | Admin, GuaranteeDept, OverseeingTeam | None | List of `EquipmentTypeResponse` | `401`, `403` |
| `POST` | `/equipment/` | GuaranteeDept | `EquipmentCreate` | `EquipmentResponse` (`201`) | `401`, `403`, `404` |
| `GET` | `/equipment/` | GuaranteeDept (all), OverseeingTeam (own organisation) | None | List of `EquipmentResponse` | `401`, `403` |
| `GET` | `/equipment/vessel/{vessel_id}` | GuaranteeDept, OverseeingTeam (own organisation) | None | List of `EquipmentResponse` | `401`, `403`, `404` |

Create equipment type request:

```json
{
  "name": "Pump",
  "manufacturer": "Acme Marine",
  "model_no": "PM-100"
}
```

Create equipment request:

```json
{
  "vessel_id": 1,
  "vendor_id": 1,
  "equipment_type_id": 1,
  "serial_no": "SN-001"
}
```

### Defects

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/defects/` | OverseeingTeam (own organisation's vessels) | `DefectCreate` | `DefectResponse` (`201`) | `400`, `401`, `403`, `404`, `422` |
| `GET` | `/defects/?skip=0&limit=50` | GuaranteeDept, OverseeingTeam, Vendor (scoped) | None | List of `DefectResponse` | `401`, `403` |
| `GET` | `/defects/{defect_id}` | GuaranteeDept, matching OverseeingTeam, assigned Vendor | None | `DefectResponse` | `401`, `403`, `404` |
| `PATCH` | `/defects/{defect_id}/status` | Per transition table (section 5) | `DefectStatusUpdate` | `DefectResponse` | `401`, `403`, `404`, `409`, `422` |
| `GET` | `/defects/{defect_id}/history` | GuaranteeDept, matching OverseeingTeam, assigned Vendor | None | List of `DefectHistoryResponse` | `401`, `403`, `404` |

Create defect request:

```json
{
  "vessel_id": 1,
  "equipment_id": 1,
  "description": "Hydraulic pressure drops during operation"
}
```

Defect response:

```json
{
  "defect_id": 1,
  "vessel_id": 1,
  "equipment_id": 1,
  "description": "Hydraulic pressure drops during operation",
  "status": "OPEN",
  "created_at": "2026-12-13",
  "cost_to_shipyard": null,
  "date_of_liquidation": null
}
```

Update status request:

```json
{
  "status": "IN_PROGRESS"
}
```

### Assignments

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/assignments/` | GuaranteeDept | `AssignmentCreate` | `AssignmentResponse` (`201`) | `401`, `403`, `404`, `409` |
| `GET` | `/assignments/?skip=0&limit=50` | GuaranteeDept | None | List of `AssignmentResponse` | `401`, `403` |
| `GET` | `/assignments/vendor_assignment` | Vendor | None | Assignments for the caller's vendor company | `401`, `403` |

Assignment request (`vendor_id` is the vendor company id):

```json
{
  "defect_id": 1,
  "vendor_id": 4
}
```

Assignment response:

```json
{
  "assignment_id": 1,
  "defect_id": 1,
  "vendor_id": 4,
  "assigned_by": 2,
  "assignment_date": "2026-12-13"
}
```

### Ingestion

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/ingestion/pdf` | OverseeingTeam, GuaranteeDept | Multipart file field `file` (`.pdf`, PDF content) | `IngestionResult` | `400`, `401`, `403`, `413` |
| `POST` | `/ingestion/email` | OverseeingTeam, GuaranteeDept | `EmailIngestionRequest` | `IngestionResult` | `400`, `401`, `403`, `422` |
| `POST` | `/ingestion/form` | OverseeingTeam, GuaranteeDept | `FormIngestionRequest` | `IngestionResult` | `401`, `403`, `422` |

Email ingestion request:

```json
{
  "subject": "Defect report for vessel Series A",
  "body": "Hydraulic pump pressure drops during operation.",
  "attachments": ["<base64-encoded-pdf>"]
}
```

Ingestion result:

```json
{
  "status": "needs_review",
  "confidence_score": 0.68,
  "review_required": true,
  "extracted_fields": {
    "vessel_name": "Series A",
    "system_equipment": "Hydraulic pump",
    "defect_description": "Pressure drops during operation"
  },
  "warnings": ["Dropped 'department': value not found in source document"]
}
```

### Assistant

| Method | Path | Auth role | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/assistant/query` | GuaranteeDept, OverseeingTeam, Vendor | `{"question": "<3–500 chars>"}` | `{answered, tool, arguments, result}` | `401`, `403`, `404`, `422`, `503` if the LLM is unavailable |

### MCP Server

Run with `D448_API_TOKEN=<access token> python -m app.mcp_server` (stdio transport). Example client configuration:

```json
{
  "mcpServers": {
    "d448": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/repo",
      "env": { "DATABASE_URL": "...", "SECRET_KEY": "...", "D448_API_TOKEN": "<access token>" }
    }
  }
}
```

| Tool | Arguments | Purpose |
| --- | --- | --- |
| `list_defects` | `status`, `vessel_id`, `equipment_id`, `created_after`, `created_before`, `text`, `limit` | Filtered defect list |
| `get_defect` | `defect_id` | One defect with full history |
| `defect_stats` | `group_by`: `status` / `vessel` / `equipment_type` | Grouped counts |
| `list_vessels` | `guarantee`: `active` / `expired` / `any`, `limit` | Vessel list |
| `expiring_guarantees` | `within_days` | Vessels whose guarantee ends soon |

## 8. Configuration & Environment Variables

All variables are documented in `.env.example`. Real values belong in `.env`, which is git-ignored.

### App and Auth

| Variable | Required | Default | Description | Example |
| --- | --- | --- | --- | --- |
| `SECRET_KEY` | Required | None (startup fails) | JWT signing key, at least 32 characters. Secret. | `openssl rand -hex 32` |
| `APP_ENV` | Optional | `development` | `production` disables `/docs` and `/openapi.json` | `production` |
| `ACCESS_TOKEN_EXPIRE_MIN` | Optional | `30` | Access token lifetime | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Optional | `7` | Refresh token lifetime | `7` |
| `LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_S` | Optional | `5` / `300` | Failed logins allowed per account+IP per window (per-IP limit is 4×) | `5` |
| `CORS_ORIGINS` | Optional | `http://localhost:3000` | Comma-separated allowed origins | `https://d448.example.com` |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | Optional | None | Bootstrap admin created on startup if both are set | |

### Ingestion and LLM

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `OLLAMA_HOST` | Optional | `http://localhost:11434` | Ollama base URL (`http://ollama:11434` in Compose) |
| `OLLAMA_MODEL` | Optional | `llama3.1:8b` | Model for extraction and tool calling; must support tool calling |
| `LLM_TIMEOUT_S` | Optional | `90` | LLM request timeout |
| `LLM_MAX_INPUT_CHARS` | Optional | `12000` | Document text passed to the model |
| `REVIEW_CONFIDENCE_THRESHOLD` | Optional | `0.75` | Below this, results are marked `needs_review` |
| `MAX_UPLOAD_MB` | Optional | `10` | Maximum PDF / attachment size |
| `MAX_PDF_PAGES` | Optional | `10` | Maximum pages per PDF |
| `MAX_EMAIL_ATTACHMENTS` | Optional | `5` | Maximum attachments per email |
| `OCR_DPI` / `OCR_TIMEOUT_S` | Optional | `200` / `120` | Rasterisation resolution and timeout |
| `MAX_CONCURRENT_INGESTIONS` | Optional | `2` | Concurrent OCR/LLM jobs per process |

### MCP Server

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `D448_API_TOKEN` | Required | None | Access token (from `POST /auth/login`) of the user the MCP server acts as |

### Database

| Variable | Required | Default | Description | Example |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | Required | None (startup fails) | SQLAlchemy connection string. Secret when it contains credentials. | `postgresql+psycopg2://d448:<password>@localhost:5432/defect_management` |

### Docker Compose

| Variable | Required | Default in compose | Description |
| --- | --- | --- | --- |
| `POSTGRES_USER` | Optional | `d448` | PostgreSQL username |
| `POSTGRES_PASSWORD` | Required | None (compose fails) | PostgreSQL password. Secret. |
| `POSTGRES_DB` | Optional | `defect_management` | PostgreSQL database name |
| `PGADMIN_EMAIL` / `PGADMIN_PASSWORD` | Required for the `tools` profile | None | pgAdmin login. Secret. |

### Frontend

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `BACKEND_URL` | Optional | `http://localhost:8000` | Server-side URL the Next.js BFF proxy uses to reach the API |

## 9. Local Development Setup

### Prerequisites

- Python 3.11+ (3.11 matches the Dockerfile and CI).
- Node.js 20+ and pnpm for the frontend.
- Docker and Docker Compose (for Option A).
- Optional: Ollama for AI features; Tesseract and Poppler for scanned PDFs when running on the host.

### Option A: Run with Docker Compose

1. Create `.env` from the template and fill in the secrets:

   ```bash
   cp .env.example .env   # set SECRET_KEY, POSTGRES_PASSWORD, ADMIN_EMAIL, ADMIN_PASSWORD
   ```

2. Start the stack and pull the model:

   ```bash
   docker compose up --build
   docker compose exec ollama ollama pull llama3.1:8b
   ```

3. Open the services (bound to localhost only):

   - API: `http://localhost:8000`
   - Swagger UI: `http://localhost:8000/docs`
   - pgAdmin (optional): `docker compose --profile tools up`, then `http://localhost:5050`

4. Log in with the `ADMIN_EMAIL` / `ADMIN_PASSWORD` you configured.

### Option B: Run on the host (SQLite, quickest)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cat > .env <<EOF
SECRET_KEY=$(openssl rand -hex 32)
DATABASE_URL=sqlite:///./d448.db
EOF

python -m scripts.seed_demo          # optional demo data (run once)
uvicorn app.main:app --reload --port 8000
```

Demo accounts (`admin`, `gd`, `ot`, `ot2`, `vendor` `@d448.example.com`) use the password printed by the seed script. To reset, delete `d448.db` and re-run the seed. For scanned PDFs on the host, also install `tesseract` and `poppler-utils` and run `pip install -r requirements-ocr.txt`.

### Frontend

```bash
cd dnlmanage-frontend
cp .env.example .env.local
pnpm install
pnpm dev                             # http://localhost:3000
```

### Tests, Linters, and Security Checks

```bash
pytest                                # backend test suite
bandit -r app -ll -ii                 # SAST (CI gate)
pip-audit -r requirements.txt -r requirements-ocr.txt
cd dnlmanage-frontend && pnpm lint && pnpm build
```

## 10. Testing Strategy

The backend has a pytest suite in `tests/` that runs against in-memory SQLite. LLM calls are replaced with fakes, so no GPU, Ollama, or OCR stack is needed. CI runs it on every push and pull request.

| Tier | Status | Notes |
| --- | --- | --- |
| Unit tests | Configured | Workflow rules, LLM extraction safeguards, grounding, confidence, query tools |
| Integration tests | Configured | Database-backed route tests through FastAPI `TestClient` |
| Authorization tests | Configured | Cross-organisation and cross-vendor IDOR/BOLA cases for every resource; role checks; token tampering (wrong key, `alg=none`, expired, wrong type) |
| AI safety tests | Configured | Prompt-injection fencing, hallucinated-value dropping, invalid model output, tool allow-listing and argument validation, scoped results |
| MCP tests | Configured | Caller identity, token validation, scoped results |
| End-to-end tests | Not configured | The frontend has typecheck, lint, and build checks but no automated browser tests |
| Coverage | Not configured | No coverage threshold |

## 11. DevSecOps Pipeline

The GitHub Actions pipeline is defined in `.github/workflows/pipeline.yml`. The workflow token is limited to `contents: read`.

Triggers:

- Push to `main`.
- Any pull request.

Jobs and stages:

| Job | Depends on | Stages |
| --- | --- | --- |
| `tests` | None | Checkout, set up Python 3.11, install `requirements-dev.txt`, run pytest |
| `sast` | None | Bandit (medium+ severity and confidence), pip-audit, Safety (informational, push only) |
| `secret_scan` | None | Gitleaks over full history |
| `image_scan` | `tests`, `sast`, `secret_scan` | Docker build, Trivy (fixable CRITICAL/HIGH), Docker Scout (informational, push only) |
| `dast_scan` | `image_scan` | Postgres service, run container with CI-only secrets, wait for `/health`, OWASP ZAP API scan against the OpenAPI spec |

Pipeline behavior:

- pytest, Bandit, pip-audit, Gitleaks, Trivy, and ZAP failures fail the build. Safety and Docker Scout are informational because they need secrets that pull requests from forks don't have.
- No artifact publishing, image push, or deployment stage is configured.

## 12. Infrastructure & IaC

No cloud infrastructure or Infrastructure-as-Code tool is present. Local infrastructure is provided by Docker Compose:

| Service | Image/build | Ports | Purpose |
| --- | --- | --- | --- |
| `db` | `postgres:16-alpine` | `127.0.0.1:5432` | PostgreSQL database, with healthcheck |
| `ollama` | `ollama/ollama` | Not published (internal network only) | Local LLM runtime |
| `backend` | Built from `Dockerfile` | `127.0.0.1:8000` | FastAPI application (non-root user, healthcheck) |
| `pgadmin` | `dpage/pgadmin4`, `tools` profile | `127.0.0.1:5050` | Optional database administration |

State and persistence:

- PostgreSQL data persists in the Docker volume `postgres_data`, Ollama models in `ollama_data`, pgAdmin state in `pgadmin_data`.
- No backup, restore, disaster recovery, remote state, or locking strategy is defined.

## 13. Observability

Logging:

- Standard library logging is configured in `app/main.py` (timestamp, level, logger name).
- Unhandled exceptions and integrity errors are logged server-side; clients receive generic messages.
- Raw document text and LLM output are not logged.
- Structured (JSON) logging is not configured.

Metrics, tracing, and alerting:

- No metrics exporter, tracing instrumentation, dashboards, alert rules, or runbooks are configured.

Health checks:

- `GET /health` returns `{"status": "ok"}`; the Docker image defines a `HEALTHCHECK` against it.
- No dedicated readiness endpoint (database or Ollama connectivity) is implemented.

## 14. Security & Compliance

Authentication and authorization:

- JWT bearer tokens (PyJWT, HS256 pinned, required claims, typed access and refresh tokens); role and organisation re-read from the database per request.
- bcrypt password hashing with a password-strength policy; per-account and per-IP login rate limiting; timing-equalised login.
- Role checks in FastAPI dependencies plus object-level authorization in `app/core/access.py`, shared by REST, the assistant, and the MCP server.
- Strict request schemas (unknown fields rejected) prevent mass assignment; list endpoints are paginated.

Application hardening:

- Explicit CORS allow-list; security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store`, CSP).
- Generic `500` responses without stack traces; OpenAPI docs disabled in production.
- Upload validation and resource limits on ingestion; blocking OCR/LLM work off the event loop.
- Frontend: JWTs in httpOnly `SameSite=Strict` cookies, `Origin` checks on mutations, proxy path allow-list, relative-only login redirects, strict CSP.

AI-specific controls:

- Untrusted document text is fenced and treated as data; LLM output is schema-constrained, validated, sanitised, and grounded against the source.
- LLM output is never executed and never written to the database without human review.
- The query assistant and MCP server can only call allow-listed, read-only, schema-validated tools scoped to the caller; the model never writes SQL.
- The LLM runs locally (Ollama), so documents and query data do not leave the host.

Secrets management:

- Secrets are read from environment variables (`python-dotenv` locally). The app refuses to start without a strong `SECRET_KEY`, and no credentials are hard-coded.
- `.env` is git-ignored. **However, `.env` was committed in the initial commit (`7a34705`) before it was untracked, so the `SECRET_KEY` and `DATABASE_URL` from that time remain in git history.** Treat those values as compromised: rotate the key and database password in any environment that used them, and consider rewriting history if the repository is public.
- No Vault, AWS Secrets Manager, SOPS, or equivalent secrets manager is configured.

Network security:

- Docker Compose binds PostgreSQL, the API, and pgAdmin to `127.0.0.1` only; Ollama is not published. The container runs as a non-root user.
- No VPC, security group, mTLS, firewall, or ingress configuration is present.

Data classification and PII:

- User and vendor email addresses, phone numbers, organisation names, and addresses are stored in PostgreSQL.
- Ingested defect PDFs, email bodies, and attachments can contain operational, vessel, personnel, or contact information. They are processed in memory and not stored; extracted drafts are returned to the requesting user only.
- No encryption-at-rest policy, data masking, retention policy, or data deletion workflow is defined in code.
