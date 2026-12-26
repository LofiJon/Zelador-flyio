"""Registro das runs tratadas, em SQLite, para não repetir trabalho."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path


class State:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(data_dir / "zelador.db", check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute(
                """create table if not exists runs (
                    key text primary key,
                    status text not null,
                    detail text not null default '{}',
                    created real not null,
                    updated real not null)"""
            )
            self._db.execute(
                "create table if not exists deliveries (id text primary key, seen real not null)"
            )
            self._db.commit()

    def seen_delivery(self, delivery_id: str) -> bool:
        """Marca a entrega como vista. Retorna True se já tinha sido vista (reenvio)."""
        if not delivery_id:
            return False
        with self._lock:
            cur = self._db.execute(
                "insert or ignore into deliveries (id, seen) values (?, ?)", (delivery_id, time.time())
            )
            self._db.commit()
            return cur.rowcount == 0

    def claim(self, key: str) -> bool:
        """Reserva uma run para trabalho. False se ela já foi reservada antes."""
        now = time.time()
        with self._lock:
            cur = self._db.execute(
                "insert or ignore into runs (key, status, created, updated) values (?, 'na fila', ?, ?)",
                (key, now, now),
            )
            self._db.commit()
            return cur.rowcount == 1

    def update(self, key: str, status: str, **detail) -> None:
        with self._lock:
            row = self._db.execute("select detail from runs where key = ?", (key,)).fetchone()
            merged = json.loads(row[0]) if row else {}
            merged.update(detail)
            self._db.execute(
                "update runs set status = ?, detail = ?, updated = ? where key = ?",
                (status, json.dumps(merged, ensure_ascii=False), time.time(), key),
            )
            self._db.commit()

    def recent(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "select key, status, detail, updated from runs order by updated desc limit ?", (limit,)
            ).fetchall()
        return [
            {"run": k, "status": s, "detail": json.loads(d), "updated": u} for k, s, d, u in rows
        ]
