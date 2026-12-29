from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from leadflow.models import LeadEvent, Status

ALLOWED = {
    Status.NEW: {Status.QUALIFYING, Status.HANDED_OVER, Status.OPTED_OUT},
    Status.QUALIFYING: {Status.SCORED, Status.HANDED_OVER, Status.OPTED_OUT},
    Status.SCORED: {Status.FOLLOW_UP_SENT, Status.HANDED_OVER, Status.CLOSED, Status.OPTED_OUT},
    Status.FOLLOW_UP_SENT: {Status.QUALIFYING, Status.HANDED_OVER, Status.CLOSED, Status.OPTED_OUT},
    Status.HANDED_OVER: {Status.CLOSED, Status.OPTED_OUT},
    Status.CLOSED: {Status.OPTED_OUT},
    Status.OPTED_OUT: set(),
}


def now() -> str:
    return datetime.now(UTC).isoformat()


class IdentityConflict(ValueError):
    """Identifiers match separate CRM records; require human resolution."""


class CRM:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self._connect() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id TEXT PRIMARY KEY, source TEXT NOT NULL, email TEXT, phone TEXT,
                extracted_fields TEXT NOT NULL DEFAULT '{}',
                score TEXT CHECK(score IN ('Hot','Warm','Cold')), reason TEXT,
                confidence REAL CHECK(confidence BETWEEN 0 AND 1),
                status TEXT NOT NULL, owner TEXT NOT NULL DEFAULT 'automation',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS identities(
                kind TEXT NOT NULL, value TEXT NOT NULL, lead_id TEXT NOT NULL
                REFERENCES leads(id), PRIMARY KEY(kind,value)
            );
            CREATE TABLE IF NOT EXISTS events(
                source TEXT NOT NULL, event_id TEXT NOT NULL, lead_id TEXT NOT NULL
                REFERENCES leads(id), message TEXT NOT NULL, received_at TEXT NOT NULL,
                PRIMARY KEY(source,event_id)
            );
            CREATE TABLE IF NOT EXISTS history(
                id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL REFERENCES leads(id),
                event TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
            );
            """)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @staticmethod
    def _keys(event: LeadEvent) -> list[tuple[str, str]]:
        keys = []
        if event.email:
            keys.append(("email", event.email))
        if event.phone:
            keys.append(("phone", event.phone))
        if event.source_contact_id:
            keys.append((event.source, event.source_contact_id))
        return keys

    @staticmethod
    def _history(conn: sqlite3.Connection, lead_id: str, event: str, details: dict) -> None:
        # History is deliberately restricted to operational fields, not raw contact data.
        conn.execute("INSERT INTO history(lead_id,event,details,created_at) VALUES(?,?,?,?)",
                     (lead_id, event, json.dumps(details), now()))

    def capture(self, event: LeadEvent) -> tuple[str, bool]:
        """Return lead id and whether a new event was accepted.

        Serialize capture transactions so retries and two channels cannot race.
        The source event ID is a separate key from the person's identity.
        """
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            previous = conn.execute("SELECT lead_id FROM events WHERE source=? AND event_id=?",
                                    (event.source, event.event_id)).fetchone()
            if previous:
                return previous["lead_id"], False

            keys = self._keys(event)
            matches = set()
            for kind, value in keys:
                hit = conn.execute("SELECT lead_id FROM identities WHERE kind=? AND value=?",
                                   (kind, value)).fetchone()
                if hit:
                    matches.add(hit["lead_id"])
            if len(matches) > 1:
                raise IdentityConflict("Conflicting identities; do not merge automatically")
            created = not matches
            lead_id = next(iter(matches)) if matches else str(uuid4())
            if created:
                conn.execute("""INSERT INTO leads(id,source,email,phone,status,created_at,updated_at)
                                VALUES(?,?,?,?,?,?,?)""",
                             (lead_id, event.source, event.email, event.phone, Status.NEW, now(), now()))
            else:
                conn.execute("""UPDATE leads SET email=COALESCE(email,?),phone=COALESCE(phone,?),
                                updated_at=? WHERE id=?""",
                             (event.email, event.phone, now(), lead_id))
            for kind, value in keys:
                conn.execute("INSERT OR IGNORE INTO identities VALUES(?,?,?)", (kind,value,lead_id))
            conn.execute("""INSERT INTO events(source,event_id,lead_id,message,received_at)
                            VALUES(?,?,?,?,?)""",
                         (event.source, event.event_id, lead_id, event.message, now()))
            self._history(conn, lead_id, "captured", {"source": event.source, "new_lead": created})
            return lead_id, True

    def transition(self, lead_id: str, target: Status) -> None:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT status FROM leads WHERE id=?", (lead_id,)).fetchone()
            if not row:
                raise LookupError("Lead not found")
            current = Status(row["status"])
            if target == current:
                return
            if target not in ALLOWED[current]:
                raise ValueError(f"Invalid status transition: {current} -> {target}")
            conn.execute("UPDATE leads SET status=?,updated_at=? WHERE id=?", (target,now(),lead_id))
            self._history(conn,lead_id,"status_changed",{"from":current,"to":target})

    def get(self, lead_id: str) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
            if row is None:
                raise LookupError("Lead not found")
            return dict(row)

    def count(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]

    def history(self, lead_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM history WHERE lead_id=? ORDER BY id",(lead_id,)).fetchall()
            return [dict(row) for row in rows]
