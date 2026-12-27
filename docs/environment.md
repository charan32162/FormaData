# Local environment

Python 3.12, Node.js 20 or newer, Docker Engine with Compose v2 or newer and PostgreSQL 16 are sufficient. PostgreSQL runs inside Compose. No paid API or cloud database is required. The host-only inventory workflow needs no Docker service.

## Configuration

Use `backend/.env.example` as a template. Keep any real `backend/.env` private. The Python settings loader reads the working directory's `.env`. Run host API and Alembic commands from `backend`. Environment variables override file values. Run Compose from the repository root with `--env-file backend/.env` if using that file.

| Setting | Default | Purpose |
|---|---|---|
| FORMADATA_DB_PASSWORD | blank | Blank disables database use in the host application. Compose requires a nonempty password. |
| FORMADATA_DB_HOST | 127.0.0.1 | Host-side PostgreSQL endpoint. Inside Compose the API uses the service name postgres. |
| FORMADATA_DB_PORT | 55432 | Host loopback port. The database container listens internally on 5432. |
| FORMADATA_DB_NAME / FORMADATA_DB_USER | formadata / formadata | Local development database and bootstrap role. These do not create application users. |
| FORMADATA_DB_POOL_SIZE | 5 | Persistent connections per engine, minimum 1 and maximum 50. |
| FORMADATA_DB_MAX_OVERFLOW | 2 | Additional connections under load, 0 to 50. |
| FORMADATA_DB_TIMEOUT | 5 | Connection and pool checkout timeout in seconds, 2 to 60. |
| FORMADATA_API_PORT | 8000 | Compose host loopback port. Match the UI's VITE_API_URL when changing this. |
| AI_PROVIDER / AI_API_KEY | mock / blank | Compose and CI use mock mode. Keep real keys out of tests. |
| CORS_ORIGINS | http://localhost:5173 | Comma-separated permitted origins for host development. |
| MAX_UPLOAD_BYTES / MAX_ROWS / MAX_COLUMNS | 10485760 / 100000 / 100 | Host upload limits. |
| SESSION_TTL_MINUTES | 30 | Lazy expiry for temporary uploads and results. Separate from metadata retention. |

The Compose API explicitly receives only database settings and mock AI settings. Use host settings for customized upload limits. The password uses Pydantic SecretStr and is passed separately to SQLAlchemy URL construction. Avoid printing expanded Compose configuration, process environments or connection URLs. Docker administrators can inspect container environment variables. The image build uses an allowlist that excludes local secrets and dependencies.

## Start a local development environment

In a fresh PowerShell window at the root, use an existing private file or initialize one once. The following refuses to replace an existing file and generates a random password locally. Keep the password for later restarts of this volume.

```powershell
if (Test-Path backend/.env) { throw "Use the existing private configuration." }
$password = python -c "import secrets; print(secrets.token_hex(32))"
if ($LASTEXITCODE -or !$password) { throw "Password generation failed" }
(Get-Content backend/.env.example) -replace '^FORMADATA_DB_PASSWORD=$', "FORMADATA_DB_PASSWORD=$password" |
    Set-Content -Encoding ascii backend/.env
Remove-Variable password
```

With a configured private file, run the following commands. Stop if any command fails.

```powershell
docker compose --env-file backend/.env --profile app config --quiet
docker compose --env-file backend/.env up -d --wait postgres
docker compose --env-file backend/.env --profile app build backend
docker compose --env-file backend/.env --profile app run --rm backend python -m alembic upgrade head
docker compose --env-file backend/.env --profile app up -d --wait
Invoke-RestMethod http://127.0.0.1:8000/api/ready
docker compose --env-file backend/.env --profile app ps
```

Run the frontend as described in the README. Do not start a second backend on the same port. For a host backend, start only the postgres service and use the [host migration instructions](migrations.md).

```powershell
docker compose --env-file backend/.env --profile app stop
docker compose --env-file backend/.env --profile app up -d --wait
docker compose --env-file backend/.env --profile app down
```

Ordinary shutdown retains the named volume. Avoid volume-removal flags. Database initialization variables take effect on the first startup of an empty volume. Changing the password file alone cannot rotate an existing PostgreSQL password. Use separate project names, credentials and ports for tests. The development bootstrap role has elevated database privileges. Separate migration and limited runtime roles before shared operation.
