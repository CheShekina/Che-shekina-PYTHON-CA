from datetime import datetime
from pydantic import BaseModel, ConfigDict


class PoolStatus(BaseModel):
    pool_class: str
    pool_size: int
    checked_in: int
    checked_out: int
    overflow: int


class CheckResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    target: str
    status: str
    severity: str
    value: float | None
    message: str | None
    taken_at: datetime


class HealthResponse(BaseModel):
    status: str
    pool: PoolStatus
    recent_checks: list[CheckResultOut]


class BackupRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target: str
    status: str
    size_mb: float | None
    verified: bool
    started_at: datetime
    finished_at: datetime | None