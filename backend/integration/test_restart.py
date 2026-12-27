import os
import re
import subprocess
import time
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.db.models import User
from app.db.repository import MetadataRepository
from app.db.session import transaction


def test_committed_row_survives_postgres_container_restart(engine, test_settings):
    """Only restart the explicitly selected disposable Postgres container."""
    container = os.environ["FORMADATA_TEST_CONTAINER"]
    if not re.fullmatch("[a-f0-9]{64}", container):
        raise ValueError("A full disposable test container ID is required.")

    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()

    ports = docker("port", container, "5432/tcp").splitlines()
    if (
        docker("inspect", "--format", "{{.Config.Image}}", container) != "postgres:16-alpine"
        or docker("exec", container, "printenv", "POSTGRES_DB") != "formadata_test"
        or docker("exec", container, "printenv", "POSTGRES_USER") != "formadata_test"
        or not any(p.endswith(f":{test_settings.formadata_db_port}") for p in ports)
    ):
        raise ValueError("Refusing to restart a container outside the test configuration.")
    with transaction(engine) as session:
        before = session.scalar(text("SELECT pg_postmaster_start_time()"))
        user = MetadataRepository(session).create_user(str(uuid4()))
    docker("restart", container)
    deadline = time.monotonic() + 45
    while True:
        try:
            with transaction(engine) as session:
                assert session.scalar(text("SELECT pg_postmaster_start_time()")) > before
                assert session.get(User, user.id).subject == user.subject
            break
        except OperationalError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)
