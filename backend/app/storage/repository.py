"""SQLite persistence of sessions, branches and the exchange tree."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.engine.types import ExchangeRecord, Playback, TurnOutcome

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    persona_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    initial_trust INTEGER NOT NULL DEFAULT 50,
    initial_rapport INTEGER NOT NULL DEFAULT 50,
    seed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS branches (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    name TEXT NOT NULL,
    forked_from_exchange_id TEXT,
    head_exchange_id TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exchanges (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    branch_id TEXT NOT NULL REFERENCES branches(id),
    parent_id TEXT REFERENCES exchanges(id),
    record_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_branches_session ON branches(session_id);
CREATE INDEX IF NOT EXISTS idx_exchanges_session ON exchanges(session_id);
"""


class NotFoundError(Exception):
    pass


class InvalidForkError(Exception):
    pass


# Columns added after v0; added to older databases on startup.
_SESSION_MIGRATIONS = {
    "initial_trust": "INTEGER NOT NULL DEFAULT 50",
    "initial_rapport": "INTEGER NOT NULL DEFAULT 50",
    "seed": "INTEGER NOT NULL DEFAULT 0",
}
_BRANCH_MIGRATIONS = {
    "finished": "INTEGER NOT NULL DEFAULT 0",
    "diagnosis": "TEXT",
    "diagnosis_judgement": "TEXT",
}


@dataclass(frozen=True)
class SessionRecord:
    id: str
    case_id: str
    persona_id: str
    created_at: str
    initial_trust: int = 50
    initial_rapport: int = 50
    seed: int = 0

    @property
    def initial(self) -> tuple[int, int]:
        return (self.initial_trust, self.initial_rapport)


@dataclass(frozen=True)
class BranchRecord:
    id: str
    session_id: str
    name: str
    forked_from_exchange_id: str | None
    head_exchange_id: str | None
    created_at: str
    finished: bool = False  # the student ended this attempt; no further questions
    diagnosis: str | None = None  # the student's final diagnosis, fixed when finishing
    diagnosis_judgement: str | None = None  # JSON of the semantic grading, if one was needed

    def __post_init__(self) -> None:
        object.__setattr__(self, "finished", bool(self.finished))  # SQLite stores 0/1


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


class Repository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            existing = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
            for column, ddl in _SESSION_MIGRATIONS.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE sessions ADD COLUMN {column} {ddl}")
            existing = {r["name"] for r in conn.execute("PRAGMA table_info(branches)")}
            for column, ddl in _BRANCH_MIGRATIONS.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE branches ADD COLUMN {column} {ddl}")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---- sessions ------------------------------------------------------

    def create_session(
        self,
        case_id: str,
        persona_id: str,
        initial: tuple[int, int] = (50, 50),
        seed: int = 0,
    ) -> tuple[SessionRecord, BranchRecord]:
        session = SessionRecord(_new_id(), case_id, persona_id, _now(), initial[0], initial[1], seed)
        branch = BranchRecord(_new_id(), session.id, "Original", None, None, _now())
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (id, case_id, persona_id, created_at, initial_trust,"
                " initial_rapport, seed) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session.id, session.case_id, session.persona_id, session.created_at,
                 session.initial_trust, session.initial_rapport, session.seed),
            )
            self._insert_branch(conn, branch)
        return session, branch

    def get_session(self, session_id: str) -> SessionRecord:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Session '{session_id}' not found")
        return SessionRecord(**dict(row))

    def delete_session(self, session_id: str) -> None:
        """Delete one consultation and its exchange tree atomically."""
        with self._connect() as conn:
            conn.execute("DELETE FROM exchanges WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM branches WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    def recent_sessions(
        self, limit: int
    ) -> tuple[tuple[SessionRecord, tuple[tuple[BranchRecord, ExchangeRecord | None], ...]], ...]:
        """Sessions with at least one turn, most recently active first, with each branch's head.

        Activity is the newest branch head (or fork) time, so continuing an old
        consultation moves it back to the top of the chat history.
        """
        query = """
            SELECT s.id, MAX(MAX(b.created_at, COALESCE(json_extract(e.record_json, '$.created_at'), ''))) AS active
            FROM sessions s
            JOIN branches b ON b.session_id = s.id
            LEFT JOIN exchanges e ON e.id = b.head_exchange_id
            GROUP BY s.id
            HAVING COUNT(e.id) > 0
            ORDER BY active DESC, s.created_at DESC
            LIMIT ?
        """
        with self._connect() as conn:
            conn.execute("BEGIN")  # Keep the IDs and their rows in the same read snapshot.
            ids = [r["id"] for r in conn.execute(query, (limit,)).fetchall()]
            if not ids:
                return ()
            marks = ",".join("?" * len(ids))
            sessions = {
                r["id"]: SessionRecord(**dict(r))
                for r in conn.execute(f"SELECT * FROM sessions WHERE id IN ({marks})", ids)
            }
            rows = conn.execute(
                f"SELECT b.*, e.record_json AS head_json FROM branches b"
                f" LEFT JOIN exchanges e ON e.id = b.head_exchange_id"
                f" WHERE b.session_id IN ({marks}) ORDER BY b.created_at",
                ids,
            ).fetchall()
        heads: dict[str, list[tuple[BranchRecord, ExchangeRecord | None]]] = {i: [] for i in ids}
        for row in rows:
            data = dict(row)
            head_json = data.pop("head_json")
            head = ExchangeRecord.model_validate_json(head_json) if head_json else None
            heads[data["session_id"]].append((BranchRecord(**data), head))
        return tuple((sessions[i], tuple(heads[i])) for i in ids)

    # ---- branches ------------------------------------------------------

    def list_branches(self, session_id: str) -> tuple[BranchRecord, ...]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM branches WHERE session_id = ? ORDER BY created_at", (session_id,)
            ).fetchall()
        return tuple(BranchRecord(**dict(r)) for r in rows)

    def get_branch(self, branch_id: str) -> BranchRecord:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Branch '{branch_id}' not found")
        return BranchRecord(**dict(row))

    def fork_branch(self, session_id: str, exchange_id: str, name: str) -> BranchRecord:
        exchange = self.get_exchange(exchange_id)
        if exchange.session_id != session_id:
            raise InvalidForkError("Exchange belongs to another session")
        if exchange.playback != "full":
            raise InvalidForkError("Only fully played patient answers can be forked")
        if exchange.walked_out:
            raise InvalidForkError("The patient left at this turn; retry from an earlier turn")
        branch = BranchRecord(_new_id(), session_id, name, exchange_id, exchange_id, _now())
        with self._connect() as conn:
            self._insert_branch(conn, branch)
        return branch

    @staticmethod
    def _insert_branch(conn: sqlite3.Connection, b: BranchRecord) -> None:
        conn.execute(
            "INSERT INTO branches (id, session_id, name, forked_from_exchange_id, head_exchange_id,"
            " created_at, finished, diagnosis, diagnosis_judgement) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (b.id, b.session_id, b.name, b.forked_from_exchange_id, b.head_exchange_id,
             b.created_at, int(b.finished), b.diagnosis, b.diagnosis_judgement),
        )

    def finish_branch(
        self, branch_id: str, diagnosis: str | None = None, judgement: str | None = None
    ) -> BranchRecord:
        """Mark an attempt as finished (idempotent); retrying means forking a new branch.

        The diagnosis is only recorded on the first finish, so it cannot be
        changed after the results (and the answer) have been seen.
        """
        with self._connect() as conn:
            updated = conn.execute(
                "UPDATE branches SET diagnosis = CASE WHEN finished = 0 THEN ? ELSE diagnosis END,"
                " diagnosis_judgement = CASE WHEN finished = 0 THEN ? ELSE diagnosis_judgement END,"
                " finished = 1 WHERE id = ?",
                (diagnosis, judgement, branch_id),
            )
            if updated.rowcount == 0:
                raise NotFoundError(f"Branch '{branch_id}' not found")
        return self.get_branch(branch_id)

    # ---- exchanges -----------------------------------------------------

    def append_exchange(
        self,
        branch: BranchRecord,
        student_text: str,
        outcome: TurnOutcome,
        depth: int,
        playback: Playback = "full",
    ) -> ExchangeRecord:
        record = ExchangeRecord(
            id=_new_id(),
            session_id=branch.session_id,
            branch_id=branch.id,
            parent_id=branch.head_exchange_id,
            depth=depth,
            student_text=student_text,
            patient_text=outcome.patient_text,
            classification=outcome.classification,
            disclosure=outcome.disclosure,
            said_fact_ids=outcome.said_fact_ids,
            attempts=outcome.attempts,
            fallback_used=outcome.fallback_used,
            playback=playback,
            timings_ms=outcome.timings_ms,
            created_at=_now(),
            relationship=outcome.relationship,
            usage=outcome.usage,
            walked_out=outcome.walked_out,
        )
        with self._connect() as conn:
            current = conn.execute(
                "SELECT head_exchange_id, finished FROM branches WHERE id = ?", (branch.id,)
            ).fetchone()
            if current is None or current["head_exchange_id"] != branch.head_exchange_id:
                raise InvalidForkError("Branch head changed concurrently; reload and retry")
            if current["finished"]:
                raise InvalidForkError("This consultation is finished; retry from an earlier turn")
            conn.execute(
                "INSERT INTO exchanges VALUES (?, ?, ?, ?, ?)",
                (record.id, record.session_id, record.branch_id, record.parent_id,
                 record.model_dump_json()),
            )
            conn.execute(
                "UPDATE branches SET head_exchange_id = ? WHERE id = ?", (record.id, branch.id)
            )
        return record

    def iter_exchanges(self, session_id: str | None = None) -> Iterator[ExchangeRecord]:
        """All stored exchanges (optionally of one session), for usage reports."""
        query = "SELECT record_json FROM exchanges"
        params: tuple[str, ...] = ()
        if session_id is not None:
            query += " WHERE session_id = ?"
            params = (session_id,)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        for row in rows:
            yield ExchangeRecord.model_validate_json(row["record_json"])

    def get_exchange(self, exchange_id: str) -> ExchangeRecord:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT record_json FROM exchanges WHERE id = ?", (exchange_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Exchange '{exchange_id}' not found")
        return ExchangeRecord.model_validate_json(row["record_json"])

    def complete_playback(self, exchange_id: str) -> ExchangeRecord:
        """Mark a displayed or completely played answer as heard, idempotently."""
        with self._connect() as conn:
            row = conn.execute("SELECT record_json FROM exchanges WHERE id = ?", (exchange_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Exchange '{exchange_id}' not found")
            exchange = ExchangeRecord.model_validate_json(row["record_json"])
            if exchange.playback != "full":
                exchange = exchange.model_copy(update={"playback": "full"})
                conn.execute("UPDATE exchanges SET record_json = ? WHERE id = ?",
                             (exchange.model_dump_json(), exchange_id))
        return exchange

    def get_path(self, head_id: str | None) -> tuple[ExchangeRecord, ...]:
        """Exchanges from the root to `head_id`, in conversation order."""
        if head_id is None:
            return ()
        query = """
            WITH RECURSIVE path(id, parent_id, record_json, hops) AS (
                SELECT id, parent_id, record_json, 0 FROM exchanges WHERE id = ?
                UNION ALL
                SELECT e.id, e.parent_id, e.record_json, path.hops + 1
                FROM exchanges e JOIN path ON e.id = path.parent_id
            )
            SELECT record_json FROM path ORDER BY hops DESC
        """
        with self._connect() as conn:
            rows = conn.execute(query, (head_id,)).fetchall()
        if not rows:
            raise NotFoundError(f"Exchange '{head_id}' not found")
        return tuple(ExchangeRecord.model_validate_json(r["record_json"]) for r in rows)
