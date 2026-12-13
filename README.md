# D-448 Liabilities & Defect Management System

Backend for tracking guarantee defects on delivered vessels: vessels, equipment, vendors, role-based users, and a defect lifecycle with a full audit trail. The project also includes AI features: OCR + LLM document ingestion, natural-language querying through LLM tool calls, and an MCP server.

**Stack:** Python · FastAPI · SQLAlchemy · PostgreSQL · Ollama (local LLM) · MCP · EasyOCR/Tesseract · Next.js · Docker · GitHub Actions

## Architecture

```
app/
  api/            REST routers (auth, vessels, equipment, vendors, defects, assignments, users,
                  ingestion, assistant)
  core/           config, JWT auth, RBAC + object-level access (access.py), rate limiting
  services/
    defect_workflow.py   defect status state machine
    query_tools.py       read-only, RBAC-scoped query tools (shared by assistant + MCP)
    query_assistant.py   NL question -> LLM tool call -> validated, scoped query
    ingestion/           PDF/OCR -> LLM extraction -> grounded, validated draft
  mcp_server.py   MCP server exposing the query tools
dnlmanage-frontend/  Next.js UI (BFF proxy, role-aware pages)
tests/            pytest suite (auth, RBAC/IDOR, workflow, ingestion, AI safety, MCP)
```

## Roles & access control

| Role | Defects | Vessels / equipment |
|---|---|---|
| `GuaranteeDept` | all; assigns vendors; accepts/rejects/closes | all; creates |
| `OverseeingTeam` | own organisation's vessels only; raises defects | own organisation only |
| `Vendor` | only defects assigned to their vendor company; starts/resolves work | none |
| `Admin` | none (user & vendor administration only) | none |

All reads go through scoped queries in `app/core/access.py`, so the REST API, the assistant and the MCP server all apply the same rules. Records outside your scope return **404**, which stops ID enumeration. Status changes must follow the state machine (`ASSIGNED → IN_PROGRESS → RESOLVED → ACCEPTED/REJECTED → CLOSED`), and only the allowed role for each step can make it.

## AI features

### Document ingestion (`POST /ingestion/pdf | /email | /form`)

PDF → pypdf text layer (or EasyOCR with a Tesseract fallback for scans) → local LLM extracts a structured guarantee-defect report.

- **Prompt-injection hardening:** the document is fenced as untrusted data, any fence tags inside it are neutralised, and the system prompt forbids following instructions found in the document.
- **Constrained output:** decoding follows a JSON schema (Ollama `format=`), and the result is validated with Pydantic. Output is sanitised: types are coerced, control characters stripped, and lengths capped.
- **Hallucination check:** every extracted value must appear in the source text. Values that don't are dropped and reported in `warnings`.
- **Computed confidence:** the score combines OCR quality and key-field coverage, minus a penalty for each dropped field. The model's own self-reported confidence is never used.
- **Human in the loop:** results are drafts (`success` / `needs_review` / `failed`), and nothing is persisted automatically.
- **Resource limits:** upload size, page count, page pixel size, attachment count, OCR timeout and the number of concurrent jobs are all bounded.

### Natural-language querying (`POST /assistant/query`)

The LLM maps a question such as *"which defects on vessel 3 are still open?"* to **one** allow-listed tool call. The arguments are validated against a strict schema (unknown fields are rejected), and the query runs with the caller's own permissions. The structured result is returned directly, so the model never writes SQL and never paraphrases numbers.

### MCP server

The same read-only tools (`list_defects`, `get_defect`, `defect_stats`, `list_vessels`, `expiring_guarantees`) are exposed to MCP clients such as Claude Desktop or Claude Code:

```json
{
  "mcpServers": {
    "d448": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/repo",
      "env": { "DATABASE_URL": "...", "SECRET_KEY": "...", "D448_API_TOKEN": "<access token from /auth/login>" }
    }
  }
}
```

The server acts as the user who owns the token. The token is re-verified on every call and results are scoped to that user's role. The server only uses the stdio transport, so it never listens on the network.

## Security measures

- **Auth:** JWT (PyJWT) with the algorithm pinned, required claims, and separate access and refresh token types. Role and organisation are re-read from the database on every request.
- **Passwords:** bcrypt, with a password-strength policy.
- **Login protection:** rate limiting per account and per IP. Response timing is the same whether or not the email exists.
- **Secrets:** a strong `SECRET_KEY` is required at startup, and there are no hard-coded credentials. The bootstrap admin comes from environment variables.
- **Input validation:** strict schemas (`extra="forbid"`) prevent mass assignment, and list endpoints are paginated.
- **HTTP hardening:** CORS allow-list and security headers. Unexpected errors return a generic 500 (no stack traces), and `/docs` is disabled in production.
- **Container:** runs as a non-root user, has a healthcheck and a `.dockerignore`. Compose binds services to localhost only, and secrets come from `.env`.
- **CI gates:** pytest, Bandit, pip-audit, Gitleaks, Trivy and an OWASP ZAP API scan. A failing check blocks the merge.

## Running

```bash
cp .env.example .env      # fill in SECRET_KEY, POSTGRES_PASSWORD, ADMIN_EMAIL, ADMIN_PASSWORD
docker compose up --build
docker compose exec ollama ollama pull llama3.1:8b
```

API docs: http://localhost:8000/docs

**Frontend** (`dnlmanage-frontend/`, Next.js): role-aware dashboard, defect workflow, AI-assisted defect
reporting with human review, fleet/vendor/user management and the NL assistant. It talks to the API
through a server-side BFF proxy that keeps JWTs in httpOnly cookies. See its README.

```bash
cd dnlmanage-frontend && cp .env.example .env.local && pnpm install && pnpm dev   # http://localhost:3000
python -m scripts.seed_demo   # optional demo data (refuses to run with APP_ENV=production)
```

> Tables are created with `create_all`. If you have a database from an older version of the schema, recreate it (or add Alembic migrations).

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite runs against in-memory SQLite. LLM calls are replaced with fakes, so no GPU, Ollama or OCR stack is needed.
