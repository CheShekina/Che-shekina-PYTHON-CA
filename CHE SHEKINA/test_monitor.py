from datetime import datetime, timezone
import subprocess
from types import SimpleNamespace
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.collectors import collect_all_checks, evaluate_connection_check, evaluate_disk_check
from app.db import get_db
from app.main import app
from app.models import BackupRun, Base


# 6a. Parametrized unit tests for check logic
@pytest.mark.parametrize(
    "active,max_conn,expected_status,expected_severity",
    [
        (10, 100, "OK", "low"),
        (75, 100, "WARN", "medium"),
        (89, 100, "WARN", "medium"),
        (90, 100, "CRITICAL", "high"),
    ],
)
def test_evaluate_connection_check_parametrized(active, max_conn, expected_status, expected_severity):
    status_val, severity_val, _, _ = evaluate_connection_check(active, max_conn)
    assert status_val == expected_status
    assert severity_val == expected_severity


@pytest.mark.parametrize(
    "used_pct,expected_status,expected_severity",
    [
        (45.0, "OK", "low"),
        (80.0, "WARN", "medium"),
        (95.0, "CRITICAL", "high"),
    ],
)
def test_evaluate_disk_check_parametrized(used_pct, expected_status, expected_severity):
    status_val, severity_val, _, _ = evaluate_disk_check(used_pct)
    assert status_val == expected_status
    assert severity_val == expected_severity


# 6b. Mocked tests for subprocess and disk usage
def test_collect_all_checks_with_mocked_subprocess_and_disk(monkeypatch):
    test_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=test_engine)
    TestingSession = sessionmaker(bind=test_engine)

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="mock_ok", stderr=""),
    )
    monkeypatch.setattr(
        "app.collectors.shutil.disk_usage",
        lambda path: SimpleNamespace(total=1000, used=850, free=150),
    )

    with TestingSession() as db:
        rows = collect_all_checks(db, target="test_db", disk_path="/mnt/data")
        assert len(rows) == 3
        by_name = {r.name: r for r in rows}
        assert by_name["db_health"].status == "OK"
        assert by_name["table_sizes"].status == "WARN"
        assert by_name["table_sizes"].value == 85.0


# 6c. API tests using rollback-per-test session with dependency overrides
def test_api_endpoints_with_rollback_session(monkeypatch):
    test_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=test_engine)

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="ok", stderr=""),
    )
    monkeypatch.setattr(
        "app.collectors.shutil.disk_usage",
        lambda path: SimpleNamespace(total=1000, used=200, free=800),
    )

    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    session.add(
        BackupRun(
            target="test_db",
            status="OK",
            size_mb=512.0,
            verified=True,
            started_at=datetime.now(timezone.utc),
            finished_at=datetime.now(timezone.utc),
        )
    )
    session.commit()

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)

        post_res = client.post("/checks/run")
        assert post_res.status_code == 201
        assert len(post_res.json()) == 3

        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json()["status"] == "ok"
        assert "pool" in health_res.json()

        conn_res = client.get("/metrics/connections")
        assert conn_res.status_code == 200
        assert all(item["name"] == "connections" for item in conn_res.json())

        sizes_res = client.get("/metrics/table-sizes")
        assert sizes_res.status_code == 200
        assert all(item["name"] == "table_sizes" for item in sizes_res.json())

        backup_res = client.get("/backups/latest")
        assert backup_res.status_code == 200
        assert backup_res.json()["target"] == "test_db"
    finally:
        app.dependency_overrides.clear()
        session.close()
        transaction.rollback()
        connection.close()