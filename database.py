"""Acesso ao banco SQLite da aplicação."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from flask import current_app, g, has_app_context


DEFAULT_CATEGORIES = (
    "Newsletters",
    "Spam Recorrente",
    "Confirmações de Pedidos",
    "Outros",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT,
    imap_uid TEXT NOT NULL,
    email_account TEXT NOT NULL,
    mailbox TEXT NOT NULL DEFAULT 'INBOX',
    sender TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '(sem assunto)',
    received_at TEXT,
    category_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente'
        CHECK (status IN ('pendente', 'deletado')),
    scanned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT,
    FOREIGN KEY (category_id) REFERENCES categories(id),
    UNIQUE(email_account, mailbox, imap_uid)
);

CREATE INDEX IF NOT EXISTS idx_emails_category_status
ON emails(category_id, status);
"""


def database_path() -> str:
    if has_app_context():
        return current_app.config["DATABASE_PATH"]
    return os.getenv("DATABASE_PATH", "instance/emails.db")


def connect(path: str | None = None) -> sqlite3.Connection:
    db_path = Path(path or database_path())
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db(path: str | None = None) -> None:
    connection = connect(path)
    try:
        connection.executescript(SCHEMA)
        connection.executemany(
            "INSERT OR IGNORE INTO categories(name) VALUES (?)",
            ((name,) for name in DEFAULT_CATEGORIES),
        )
        connection.commit()
    finally:
        connection.close()


def category_id(connection: sqlite3.Connection, name: str) -> int:
    row = connection.execute(
        "SELECT id FROM categories WHERE name = ?", (name,)
    ).fetchone()
    if row is None:
        cursor = connection.execute(
            "INSERT INTO categories(name) VALUES (?)", (name,)
        )
        return int(cursor.lastrowid)
    return int(row["id"])


def save_email(connection: sqlite3.Connection, email_data: dict[str, Any]) -> bool:
    """Insere uma mensagem ainda desconhecida e informa se houve inserção."""
    cat_id = category_id(connection, email_data["category"])
    cursor = connection.execute(
        """
        INSERT OR IGNORE INTO emails (
            message_id, imap_uid, email_account, mailbox, sender,
            subject, received_at, category_id, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pendente')
        """,
        (
            email_data.get("message_id"),
            email_data["imap_uid"],
            email_data["email_account"],
            email_data.get("mailbox", "INBOX"),
            email_data.get("sender", ""),
            email_data.get("subject", "(sem assunto)"),
            email_data.get("received_at"),
            cat_id,
        ),
    )
    return cursor.rowcount == 1


def mark_deleted(connection: sqlite3.Connection, email_ids: Iterable[int]) -> None:
    ids = tuple(email_ids)
    if not ids:
        return
    placeholders = ",".join("?" for _ in ids)
    connection.execute(
        f"""
        UPDATE emails
        SET status = 'deletado', deleted_at = CURRENT_TIMESTAMP
        WHERE id IN ({placeholders}) AND status = 'pendente'
        """,
        ids,
    )


def init_app(app: Any) -> None:
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db(app.config["DATABASE_PATH"])
