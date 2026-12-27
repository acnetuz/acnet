"""SQLite persistence: the in-memory repositories, written through to one database file.

Queries and uniqueness rules are the ones in `memory/repos.py`. Every record is one row of JSON, loaded at startup,
so this needs a single backend process (rate limits already do) and data that fits in memory.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from acnet.domain.admin import AdminGrant, AdminRecipient
from acnet.domain.custom_domain import CustomDomain
from acnet.domain.forwarding import SEND_WINDOW, Forwarding, ForwardingSend
from acnet.domain.institution import Institution
from acnet.domain.mailbox import Mailbox
from acnet.domain.outbound import OutboundRequest
from acnet.domain.transfer import Transfer
from acnet.domain.user import User
from acnet.infrastructure.memory.repos import MemoryStore

# MemoryStore attribute -> (record type, key type)
_TABLES: dict[str, tuple[type, Callable[[str], Any]]] = {
    "users": (User, str),
    "institutions": (Institution, str),
    "mailboxes": (Mailbox, str),
    "transfers": (Transfer, str),
    "outbound": (OutboundRequest, str),
    "custom_domains": (CustomDomain, str),
    "forwarding": (Forwarding, str),
    "admin_recipients": (AdminRecipient, int),
    "admin_tokens": (AdminGrant, str),
    "admin_sessions": (AdminGrant, str),
}
_SENDS = "forwarding_sends"


class _Table(dict):
    """A repository's `items`: the row is written first, so a failed write leaves memory unchanged."""

    def __init__(self, db: sqlite3.Connection, table: str, model: type, key_type: Callable[[str], Any]) -> None:
        self._db, self._table, self._codec = db, table, TypeAdapter(model)
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} (key TEXT PRIMARY KEY, doc TEXT NOT NULL)")
        rows = db.execute(f"SELECT key, doc FROM {table}")
        super().__init__((key_type(key), self._codec.validate_json(doc)) for key, doc in rows)

    def __setitem__(self, key: Any, value: Any) -> None:
        self._db.execute(
            f"INSERT INTO {self._table} VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET doc = excluded.doc",
            (str(key), self._codec.dump_json(value).decode()),
        )
        super().__setitem__(key, value)

    def pop(self, key: Any, default: Any = None) -> Any:
        self._db.execute(f"DELETE FROM {self._table} WHERE key = ?", (str(key),))
        return super().pop(key, default)


class _Log(list):
    """Forwarding code sends; rows older than the rate-limit window are dropped at startup."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self._db, self._codec = db, TypeAdapter(ForwardingSend)
        db.execute(f"CREATE TABLE IF NOT EXISTS {_SENDS} (key TEXT PRIMARY KEY, doc TEXT NOT NULL)")
        cutoff = datetime.now(UTC) - SEND_WINDOW
        kept = []
        for key, doc in db.execute(f"SELECT key, doc FROM {_SENDS}").fetchall():
            send = self._codec.validate_json(doc)
            if send.at > cutoff:
                kept.append(send)
            else:
                db.execute(f"DELETE FROM {_SENDS} WHERE key = ?", (key,))
        super().__init__(kept)

    def append(self, send: ForwardingSend) -> None:
        self._db.execute(f"INSERT INTO {_SENDS} VALUES (?, ?)", (send.id, self._codec.dump_json(send).decode()))
        super().append(send)


class SqliteStore(MemoryStore):
    def __init__(self, path: Path | str) -> None:
        super().__init__()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Autocommit: each repository write is one atomic statement.
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        for name, (model, key_type) in _TABLES.items():
            getattr(self, name).items = _Table(self._db, name, model, key_type)
        self.forwarding.sends = _Log(self._db)
        self._purge_expired_grants()

    def _purge_expired_grants(self) -> None:
        now = datetime.now(UTC)
        for repo in (self.admin_tokens, self.admin_sessions):
            for key in [k for k, grant in repo.items.items() if grant.expires_at <= now]:
                repo.items.pop(key)

    def close(self) -> None:
        self._db.close()
