"""Numbered schema migrations. The applied version lives in ``PRAGMA user_version``.

To change the schema, add a new SQL file next to this one and append ``(n, "file.sql")``
to ``MIGRATIONS``. Never edit an applied migration.
"""

from __future__ import annotations

import sqlite3
from importlib import resources

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (1, "schema.sql"),
    (2, "0002_article_cache.sql"),
    (3, "0003_paper.sql"),
    (4, "0004_reader.sql"),
    (5, "0005_reader_features.sql"),
    (6, "0006_paper_cards.sql"),
    (7, "0007_paper_links.sql"),
    (8, "0008_board.sql"),
)
LATEST_VERSION = MIGRATIONS[-1][0]


class SchemaTooNewError(RuntimeError):
    """The database was written by a newer Agentware than this one."""


def current_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0])


def _load(name: str) -> str:
    return resources.files("agentware.store").joinpath(name).read_text(encoding="utf-8")


def migrate(conn: sqlite3.Connection) -> int:
    """Apply every pending migration, each in its own transaction. Returns the new version."""
    version = current_version(conn)
    if version > LATEST_VERSION:
        raise SchemaTooNewError(
            f"This database uses schema version {version}, but this Agentware only knows "
            f"up to version {LATEST_VERSION}. Update Agentware, or set AGENTWARE_HOME to "
            "another folder."
        )
    for number, name in MIGRATIONS:
        if number <= version:
            continue
        script = f"BEGIN IMMEDIATE;\n{_load(name)}\nPRAGMA user_version = {number};\nCOMMIT;"
        try:
            conn.executescript(script)
        except sqlite3.Error:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            # Another process may have applied the same migration first.
            if current_version(conn) >= number:
                continue
            raise
        version = number
    return current_version(conn)
