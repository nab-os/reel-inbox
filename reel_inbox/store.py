"""Persistent job queue in SQLite, so shares survive restarts."""

from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

MAX_ATTEMPTS = 3
RETRY_DELAY = 15 * 60  # seconds before a failed job is tried again

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY,
    url         TEXT NOT NULL,
    folder      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',  -- queued, running, done, failed
    attempts    INTEGER NOT NULL DEFAULT 0,
    not_before  REAL NOT NULL DEFAULT 0,
    created     REAL NOT NULL,
    updated     REAL NOT NULL,
    result      TEXT NOT NULL DEFAULT '',        -- Nextcloud path, or the error
    UNIQUE (url, folder)
);
"""


@dataclass
class Job:
    id: int
    url: str
    folder: str
    status: str
    attempts: int
    result: str


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        # One connection shared by the HTTP threads and the worker: every use
        # goes through this lock. sqlite3 caches prepared statements per
        # connection, so two threads running the same query concurrently can
        # read each other's rows.
        self._lock = threading.RLock()
        self.wake = threading.Event()
        # Jobs interrupted by a restart go back to the queue.
        self._db.execute("UPDATE jobs SET status='queued' WHERE status='running'")

    def _job(self, row) -> Job | None:
        return Job(*row) if row else None

    def add(self, url: str, folder: str) -> tuple[Job, bool]:
        """Queue a share. Returns (job, created); a repeat share of the same
        link into the same folder returns the existing job (re-queued if it failed)."""
        now = time.time()
        with self._lock:
            row = self._db.execute(
                "SELECT id FROM jobs WHERE url=? AND folder=?", (url, folder)).fetchone()
            if row:
                self._db.execute(
                    "UPDATE jobs SET status='queued', attempts=0, not_before=0, updated=? "
                    "WHERE id=? AND status='failed'", (now, row[0]))
                created = False
                job_id = row[0]
            else:
                job_id = self._db.execute(
                    "INSERT INTO jobs (url, folder, created, updated) VALUES (?,?,?,?)",
                    (url, folder, now, now)).lastrowid
                created = True
            job = self.get(job_id)
        self.wake.set()
        return job, created

    def get(self, job_id: int) -> Job | None:
        with self._lock:
            return self._job(self._db.execute(
                "SELECT id, url, folder, status, attempts, result FROM jobs WHERE id=?",
                (job_id,)).fetchone())

    def recent(self, n: int = 20) -> list[Job]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, url, folder, status, attempts, result FROM jobs "
                "ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [Job(*r) for r in rows]

    def claim(self) -> Job | None:
        """Take the oldest runnable job and mark it running."""
        with self._lock:
            row = self._db.execute(
                "SELECT id FROM jobs WHERE status='queued' AND not_before<=? "
                "ORDER BY id LIMIT 1", (time.time(),)).fetchone()
            if not row:
                return None
            self._db.execute(
                "UPDATE jobs SET status='running', attempts=attempts+1, updated=? WHERE id=?",
                (time.time(), row[0]))
            return self.get(row[0])

    def finish(self, job_id: int, result: str) -> None:
        with self._lock:
            self._db.execute("UPDATE jobs SET status='done', result=?, updated=? WHERE id=?",
                             (result, time.time(), job_id))

    def fail(self, job_id: int, error: str, retry: bool = True) -> bool:
        """Record a failure. Returns True if the job will be retried later."""
        with self._lock:
            job = self.get(job_id)
            again = retry and job is not None and job.attempts < MAX_ATTEMPTS
            self._db.execute(
                "UPDATE jobs SET status=?, result=?, not_before=?, updated=? WHERE id=?",
                ("queued" if again else "failed", error[-2000:],
                 time.time() + RETRY_DELAY if again else 0, time.time(), job_id))
        return again
