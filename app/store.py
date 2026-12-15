"""SQLite store for reviewer decisions and vendor rules learned this month."""
from __future__ import annotations

import json
import sqlite3
import time


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""
            create table if not exists decisions (
                doc_id text primary key, action text not null, patch text not null, at real not null);
            create table if not exists learned (
                vendor text primary key, account text not null, at real not null);
        """)

    def decisions(self) -> dict:
        rows = self.db.execute("select doc_id, action, patch, at from decisions")
        return {d: {"action": a, "patch": json.loads(p), "at": at} for d, a, p, at in rows}

    def learned(self) -> dict:
        return dict(self.db.execute("select vendor, account from learned"))

    def save(self, doc_id: str, action: str, patch: dict, learned: dict) -> None:
        now = time.time()
        with self.db:
            self.db.execute("insert or replace into decisions values (?, ?, ?, ?)",
                            (doc_id, action, json.dumps(patch), now))
            for vendor, account in learned.items():
                self.db.execute("insert or replace into learned values (?, ?, ?)", (vendor, account, now))

    def reset(self) -> None:
        with self.db:
            self.db.execute("delete from decisions")
            self.db.execute("delete from learned")
