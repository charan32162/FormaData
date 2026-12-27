# Applying and testing migrations

Phase B1 starts with `0001_b1`, the first version of the metadata schema. Phase A had no database tables to migrate. Existing Phase A browser sessions cannot be recovered from a restart. There is no import or backfill of real data.

## Apply an upgrade

Follow [environment setup](environment.md) first. Start the PostgreSQL service, activate the project's Python environment, and install `backend/requirements.txt`. For a host installation use the following from the repository root.

```powershell
Push-Location backend
python -m alembic current
python -m alembic upgrade head
python -m alembic current
python -m alembic check
Pop-Location
```

The equivalent Compose command after building the backend is `docker compose --env-file backend/.env --profile app run --rm backend python -m alembic upgrade head`. Check for `0001_b1 (head)` and no pending upgrade operations. The app never creates tables during startup. When the database is configured, `GET /api/ready` checks the revision and required table names. A 503 indicates a connection problem or missing schema. The liveness endpoint remains independent.

An upgrade uses Alembic's PostgreSQL transaction. After a failure inspect `current` and the reported constraint, connection or permission problem before retrying. Preserve existing volumes and obtain a verified backup before changing valuable data. For future changes use `python -m alembic revision --autogenerate -m "Describe the change"`, inspect the generated operations and explicitly handle data conversions, check constraints and renames. Alembic comparison alone cannot prove every business rule.

## Isolated integration tests

Use a separate PowerShell window at the repository root, with Python dependencies installed and Docker running. The following targets a dedicated test project and a loopback port distinct from development. Use a private test-only password and reuse it when reusing the named test volume. Choose a different project and port if either is already used for something else. This test **restarts its selected PostgreSQL container**.

```powershell
$env:COMPOSE_PROJECT_NAME = "formadata_b1_test"
$env:FORMADATA_DB_HOST = "127.0.0.1"
$env:FORMADATA_DB_PORT = "56483"
$env:FORMADATA_DB_NAME = "formadata_test"
$env:FORMADATA_DB_USER = "formadata_test"
$secret = Read-Host "Dedicated test database password" -AsSecureString
$env:FORMADATA_DB_PASSWORD = ([PSCredential]::new("test", $secret)).GetNetworkCredential().Password
$env:AI_PROVIDER = "mock"
$env:AI_API_KEY = ""
$env:PYTHONPATH = (Resolve-Path backend).Path
docker compose up -d --wait postgres
if ($LASTEXITCODE) { throw "Test PostgreSQL did not start" }
$env:FORMADATA_TEST_CONTAINER = docker compose ps -q postgres
python -m pytest backend/integration -q
docker compose down
```

Close the test shell afterwards. Ordinary `down` retains the named volume. The test role needs database-creation rights on this isolated server. The tests ignore the developer's dotenv file for database selection and require the loopback address, explicit test database, role and password. They create fresh `formadata_test_<uuid>` databases and drop only the databases they just created. Test SQL never targets the development database.

The migration test verifies an empty starting point, upgrade to head twice, model comparison, check-constraint names, downgrade to base and re-upgrade. Downgrading this initial migration removes all nine application tables. **Use only the automated disposable test for downgrade.** No application table should remain after that downgrade. Alembic may retain its own revision table.

The restart test checks the full container ID, image, test role, database and published port before restarting it. It commits a unique row, verifies the server start time changed, and reads the same row again through the pool. The CI job uses the runner's PostgreSQL service container and fixed loopback port 56483 so connections can recover after restart. Authentication uses an ephemeral test value. It never needs an AI key or a hosted database.
