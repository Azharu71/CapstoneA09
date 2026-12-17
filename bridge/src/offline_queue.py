"""Antrean SQLite untuk penulisan yang gagal karena internet putus, plus cache kecil (kv)."""
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone

MAX_ROWS = 50_000  # batas agar kartu SD tidak penuh; yang tertua dibuang


class OfflineQueue:
    def __init__(self, path: str):
        d = os.path.dirname(os.path.abspath(path))
        os.makedirs(d, exist_ok=True)
        self._lock = threading.Lock()
        self._c = sqlite3.connect(path, check_same_thread=False)
        self._c.execute(
            "create table if not exists q (id integer primary key autoincrement, "
            "tbl text not null, row text not null, conflict text not null, "
            "ignore_dup integer not null, created_at text not null)"
        )
        self._c.execute("create table if not exists kv (k text primary key, v text not null)")
        self._c.commit()

    def add(self, tbl: str, row: dict, conflict: str, ignore_dup: bool) -> None:
        with self._lock:
            self._c.execute(
                "insert into q (tbl,row,conflict,ignore_dup,created_at) values (?,?,?,?,?)",
                (tbl, json.dumps(row, default=str), conflict, int(ignore_dup),
                 datetime.now(timezone.utc).isoformat()),
            )
            self._c.execute(
                "delete from q where id <= (select max(id) from q) - ?", (MAX_ROWS,)
            )
            self._c.commit()

    def peek(self, n: int = 100):
        with self._lock:
            cur = self._c.execute(
                "select id,tbl,row,conflict,ignore_dup from q order by id limit ?", (n,)
            )
            return [(i, t, json.loads(r), c, bool(g)) for i, t, r, c, g in cur.fetchall()]

    def delete(self, qid: int) -> None:
        with self._lock:
            self._c.execute("delete from q where id=?", (qid,))
            self._c.commit()

    def size(self) -> int:
        with self._lock:
            return self._c.execute("select count(*) from q").fetchone()[0]

    def kv_get(self, k: str):
        with self._lock:
            r = self._c.execute("select v from kv where k=?", (k,)).fetchone()
            return r[0] if r else None

    def kv_set(self, k: str, v: str) -> None:
        with self._lock:
            self._c.execute("insert or replace into kv (k,v) values (?,?)", (k, v))
            self._c.commit()
