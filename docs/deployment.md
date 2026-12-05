# Production deployment

## Live URLs

| Destination | URL |
| --- | --- |
| Short domain (redirects to the website) | https://debate-agora.app/ |
| Website | https://debate-agora.beringtech.com/ |
| Workspace | https://debate-agora.beringtech.com/app |
| Readiness check | https://debate-agora.beringtech.com/readyz |

The application is hosted on AWS Lightsail. Cloudflare proxies the public domain to Nginx over HTTPS; Nginx forwards application requests to Gunicorn on the server's loopback interface. Flask serves the frontend and API, and SQLite stores accounts, conversations, attachments, and reply allowances.

`debate-agora.app` redirects to `https://debate-agora.beringtech.com` using a
Cloudflare Single Redirect (301). Both HTTP and HTTPS requests retain their path
and query string, including conversation and sharing parameters. Users then use
the original hostname's login session. The original hostname remains the
configured public URL for email invitations and the school client's backend;
neither the school package nor `GIZMOAPP_PUBLIC_URL` changes.

GitHub contains the application source. A push to `main` does not automatically update the live service. Local development and production use separate databases and accounts.

## Configuration

Start with [`.env.example`](../.env.example). Keep real credentials in the server's protected environment, outside Git.

| Setting | Production value or purpose |
| --- | --- |
| `GIZMOAPP_SHELL` | `text` |
| `GIZMOAPP_ENV` | `production`; enables secure session cookies |
| `GIZMOAPP_PUBLIC_URL` | `https://debate-agora.beringtech.com` for this deployment |
| `GIZMOAPP_URL_PREFIX` | Empty for this deployment; `/app` is the workspace route |
| `GIZMOAPP_SECRET_KEY` | A unique, persistent secret |
| `GIZMOAPP_DB_PATH` | An absolute path in persistent, writable storage |
| `GIZMOAPP_AUTO_MIGRATE` | `0`; run migrations explicitly before starting |
| `GIZMOAPP_TRUST_PROXY` | `1` only behind a trusted proxy that overwrites forwarded headers |
| `GIZMOAPP_SQLITE_JOURNAL_MODE` | `WAL` |
| `GIZMOAPP_SQLITE_SYNCHRONOUS` | `FULL` |
| `GIZMO_LLM_API_KEY`, `GIZMO_LLM_BASE_URL`, `GIZMO_LLM_MODEL` | Server-side model connection |
| `RESEND_API_KEY`, `RESEND_FROM_EMAIL` | Email provider credentials and verified sender |
| `GIZMO_ACCOUNT_STARTER_REPLIES` | `50` |
| `GIZMO_ACCOUNT_INVITE_REWARD` | `100` for each eligible account |

For another installation, replace the public URL with that installation's own HTTPS origin. It must be reachable by email recipients.

## Service and proxy

The checked-in [Gunicorn configuration](../deploy/gunicorn.conf.py) defaults to one worker, eight threads, and `127.0.0.1:8001`. Run `server.wsgi:app` from the repository root under a service manager and a dedicated service user.

Nginx must disable response buffering for streamed replies and allow enough time for a reply to finish. Keep the default request-body limit at 1 MiB and allow 21 MiB on `/api/debate/attachments` for files and multipart overhead. Overwrite forwarded headers, restrict trusted client-IP headers to the proxy's published address ranges, and reject unknown hostnames.

The live deployment uses Cloudflare Full (strict) for this hostname, a valid origin TLS certificate with automatic renewal, and an HTTP-to-HTTPS redirect. Public web ports are 80 and 443; SSH is restricted to the operator and AWS browser access.

The short domain has a proxied apex A record and retains its own Nginx site at
`/etc/nginx/sites-available/debate-agora.app`, forwarding to the same loopback
upstream with the existing proxy snippet and request limits. Cloudflare redirects
normal traffic before it reaches that site. The rule matches only
`debate-agora.app`, targets
`concat("https://debate-agora.beringtech.com", http.request.uri.path)`, and has
query-string preservation enabled. It excludes `/.well-known/acme-challenge/`
so origin certificate renewal requests are not redirected to the old domain.
Its independent
Let's Encrypt certificate is named `debate-agora.app`; Cloudflare uses Full
(strict). The Certbot deploy hook
`/etc/letsencrypt/renewal-hooks/deploy/reload-debate-agora-nginx` validates and
reloads Nginx after certificate renewal. Keep both hostnames configured in future
proxy changes. No application restart or database migration was needed for the
domain configuration or redirect.

## Updates and backups

1. Run `make validate` before releasing application changes. Tests use temporary databases and mocked providers.
2. Load the same protected environment as the running service. Create a consistent backup with `.venv/bin/python server/manage.py backup-db --shell text` and retain it outside Git.
3. Stop the application service before changing the running checkout or schema. Install any changed Python requirements, then run `.venv/bin/python server/manage.py init-db --shell text` to apply migrations.
4. Run `.venv/bin/python server/manage.py check-ready --shell text`, restart the application service, and check the public website, workspace, and readiness URL.

Production creates a daily SQLite backup and retains the latest 14 copies on the server. These local backups do not protect against losing the whole instance; maintain a separate protected copy before destructive maintenance. Never commit database files, backups, logs, private keys, or real environment files.

## School client compatibility and administration

The school frontend is independently released. Keep the existing `/api/account/*`,
`/api/debate/*`, attachments and SSE payloads compatible; this release requires no
school code, login or storage changes. Admin assets are served separately.

`/admin` and `/admin/` offer the default sign-in screen. Administration
requires both the verified account configured in `GIZMO_ADMIN_EMAIL` and its existing
`account_admins` record. A hidden URL is not the authorization boundary. Business
exports exclude password hashes, authentication sessions, verification codes,
provider credentials and invitation bearer tokens. Each administrative change
requires CSRF, a reason and an idempotency key; sensitive reads/downloads are also
audited. Suspension is reversible; no permanent account deletion is exposed.

Migration 21 adds invitation slots, suspension flags, conversation blocking,
audit and provider usage records. Existing accounts, wallets and messages are
preserved. Existing invitation/reward records backfill lifetime slots, including
failed deliveries (timeouts may have delivered). Retrying the same recipient
reuses its slot. Previously awarded credits are not clawed back. More than five
historic recipients remain readable but no further recipients/rewards qualify.
Unrewarded signups can still register with the normal starter allowance. Shared
conversation invitations do not grant referral rewards and remain separate.

Model usage displays provider counts only; missing counts are marked unavailable.
Historical token usage cannot be recovered. Reply balances and the debit ledger
remain the authoritative product allowance, independently of model token counts.

### Configurable operator identity

Set `GIZMO_ADMIN_EMAIL` to the verified operator account, `GIZMO_ADMIN_USERNAME`
to the independent login name, and `GIZMO_ADMIN_PASSWORD_HASH` to a Werkzeug
password hash. These are private deployment configuration; no identity or password
is preconfigured in the repository. Set `GIZMO_ADMIN_SLUG` to the single path
segment following `/admin/`, or leave it empty for the default `/admin` login.
With a custom slug configured, the bare `/admin` route remains unavailable.

Before upgrading an existing installation that previously used a fixed identity,
set the operator email and existing URL slug in its server environment **before**
restarting with the new code. Preserve the existing username and password hash.
The account/grant, audit history and school API response formats are unchanged.
No database migration or administrator reseeding is needed for this change.
