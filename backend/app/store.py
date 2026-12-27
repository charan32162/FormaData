from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4

import pandas as pd

from app.config import get_settings
from app.schemas import ProcessRequest, DatasetProfile, QuarantineEntry

MAX_ACTIVE_DATASETS = 10
MAX_PROCESSED_SESSIONS = 10


@dataclass
class DatasetSession:
    frame: pd.DataFrame
    profile: DatasetProfile
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ProcessedSession:
    cleaned: pd.DataFrame
    issues: list[dict[str, int | str]]
    quarantine: list[QuarantineEntry]
    report: dict[str, int | float | str | list[str]]
    plan: ProcessRequest | None = None
    history: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SessionStore:
    """Short-lived in-memory workspace; parsed frames and profiles share one lifetime."""

    def __init__(self) -> None:
        self.datasets: dict[str, DatasetSession] = {}
        self.processed: dict[str, ProcessedSession] = {}
        self.lock = RLock()

    def _expire(self) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=get_settings().session_ttl_minutes)
        expired = [key for key, value in self.datasets.items() if value.created_at < cutoff]
        for key in expired:
            self.datasets.pop(key, None)
        expired_processed = [key for key, value in self.processed.items() if value.created_at < cutoff]
        for key in expired_processed:
            self.processed.pop(key, None)

    def add_dataset(self, frame: pd.DataFrame, profile: DatasetProfile) -> None:
        with self.lock:
            self._expire()
            if len(self.datasets) >= MAX_ACTIVE_DATASETS:
                oldest = min(self.datasets, key=lambda key: self.datasets[key].created_at)
                self.datasets.pop(oldest, None)
            self.datasets[profile.upload_id] = DatasetSession(frame=frame, profile=profile)

    def get_dataset(self, session_id: str) -> DatasetSession | None:
        with self.lock:
            self._expire()
            return self.datasets.get(session_id)

    def add_processed(self, result: ProcessedSession) -> str:
        with self.lock:
            self._expire()
            if len(self.processed) >= MAX_PROCESSED_SESSIONS:
                oldest = min(self.processed, key=lambda key: self.processed[key].created_at)
                self.processed.pop(oldest, None)
            process_id = str(uuid4())
            self.processed[process_id] = result
            return process_id

    def get_processed(self, process_id: str) -> ProcessedSession | None:
        with self.lock:
            self._expire()
            return self.processed.get(process_id)


store = SessionStore()
