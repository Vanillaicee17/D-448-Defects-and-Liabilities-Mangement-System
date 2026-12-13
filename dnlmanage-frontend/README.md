# D-448 frontend (Next.js)

Role-aware UI for the D-448 Defects & Liabilities backend: dashboard, defects (list, detail,
workflow actions, vendor assignment), AI-assisted defect reporting (PDF / email → OCR + LLM
extraction → human review), vessels, equipment, vendors, user administration and the
natural-language assistant.

```bash
cp .env.example .env.local   # BACKEND_URL=http://localhost:8000
pnpm install
pnpm dev                     # http://localhost:3000
```

## Security design

- **BFF proxy** (`app/api/backend/[...path]`): the browser only talks to this app. Tokens are kept
  in `httpOnly`, `SameSite=Strict` cookies set by `app/api/auth/login`, so JavaScript can't read them,
  and the proxy adds the `Authorization` header server-side, refreshing expired access tokens transparently.
- Mutating requests must carry a same-origin `Origin` header (CSRF defence in depth).
- Only an allow-list of API areas is proxied (`/docs`, `/openapi.json`, `/auth/refresh` are not reachable).
- `proxy.ts` redirects signed-out visitors to `/login`; `?next=` redirects are restricted to relative paths.
- Strict CSP (`connect-src 'self'`), `X-Frame-Options: DENY`, no `X-Powered-By`.
- The UI hides actions a role can't take, but the backend enforces every rule.
