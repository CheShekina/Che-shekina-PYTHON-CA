from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.collectors import collect_all_checks
from app.db import engine, get_db
from app.models import BackupRun, CheckResult
from app.schemas import BackupRunOut, CheckResultOut, HealthResponse, PoolStatus

app = FastAPI(title="dbaops-monitor API", version="1.0.0")
STATIC_DIR = Path(__file__).resolve().parent / "static"


def read_pool_status() -> PoolStatus:
    pool = engine.pool
    has_counts = hasattr(pool, "size") and hasattr(pool, "checkedin")
    return PoolStatus(
        pool_class=type(pool).__name__,
        pool_size=pool.size() if has_counts else 0,
        checked_in=pool.checkedin() if has_counts else 0,
        checked_out=pool.checkedout() if hasattr(pool, "checkedout") else 0,
        overflow=pool.overflow() if hasattr(pool, "overflow") else 0,
    )


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", response_model=HealthResponse)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    recent = (
        db.query(CheckResult)
        .order_by(CheckResult.taken_at.desc(), CheckResult.id.desc())
        .limit(20)
        .all()
    )
    return HealthResponse(
        status="ok",
        pool=read_pool_status(),
        recent_checks=recent,
    )


@app.get("/metrics/connections", response_model=list[CheckResultOut])
def get_connection_metrics(db: Session = Depends(get_db)) -> list[CheckResultOut]:
    return (
        db.query(CheckResult)
        .filter(CheckResult.name == "connections")
        .order_by(CheckResult.taken_at.desc(), CheckResult.id.desc())
        .all()
    )


@app.get("/metrics/table-sizes", response_model=list[CheckResultOut])
def get_table_size_metrics(db: Session = Depends(get_db)) -> list[CheckResultOut]:
    return (
        db.query(CheckResult)
        .filter(CheckResult.name == "table_sizes")
        .order_by(CheckResult.taken_at.desc(), CheckResult.id.desc())
        .all()
    )


@app.get("/backups/latest", response_model=BackupRunOut)
def get_latest_backup(db: Session = Depends(get_db)) -> BackupRunOut:
    latest = (
        db.query(BackupRun)
        .order_by(BackupRun.started_at.desc(), BackupRun.id.desc())
        .first()
    )
    if latest is None:
        raise HTTPException(status_code=404, detail="No backup runs found")
    return latest


@app.post("/checks/run", response_model=list[CheckResultOut], status_code=status.HTTP_201_CREATED)
def trigger_checks_run(db: Session = Depends(get_db)) -> list[CheckResultOut]:
    return collect_all_checks(db)