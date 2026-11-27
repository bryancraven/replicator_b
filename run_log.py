"""Append simulation metric rows to a SQLite file."""

import sqlite3
from typing import List, Tuple


def _connect(db_path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(db_path)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS metrics (hour REAL, completed INTEGER, blocked INTEGER)"
    )
    return connection


def append_metric(db_path: str, hour: float, completed: int, blocked: int) -> None:
    connection = _connect(db_path)
    try:
        connection.execute(
            "INSERT INTO metrics (hour, completed, blocked) VALUES (?, ?, ?)",
            (hour, completed, blocked),
        )
        connection.commit()
    finally:
        connection.close()


def read_metrics(db_path: str) -> List[Tuple[float, int, int]]:
    connection = _connect(db_path)
    try:
        rows = connection.execute(
            "SELECT hour, completed, blocked FROM metrics ORDER BY rowid"
        ).fetchall()
        return [(float(hour), int(completed), int(blocked)) for hour, completed, blocked in rows]
    finally:
        connection.close()
