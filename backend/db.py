# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("TEAPILE_DATA") or "/data")


def _db_path() -> Path:
    # 动态读取，便于测试用 TEAPILE_DATA 做库级隔离；生产环境变量固定时行为不变
    return Path(os.environ.get("TEAPILE_DATA") or "/data") / "teapile.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS leaf_intake(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intake_no TEXT NOT NULL, garden TEXT NOT NULL, wet_kg REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS pile_batch(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pile_no TEXT NOT NULL, intake_no TEXT NOT NULL, target_moisture REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS turn_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  turn_no TEXT NOT NULL, pile_no TEXT NOT NULL, gap_hours REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS climate_patrol(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  patrol_no TEXT NOT NULL, pile_no TEXT NOT NULL, temp_c REAL NOT NULL, rh_pct REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS moisture_test(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_no TEXT NOT NULL, pile_no TEXT NOT NULL, moisture_pct REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS ferment_judge(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  judge_no TEXT NOT NULL, pile_no TEXT NOT NULL, score REAL NOT NULL, rank TEXT NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS dry_store(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  store_no TEXT NOT NULL, pile_no TEXT NOT NULL, days REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS blend_seal(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  blend_no TEXT NOT NULL, pile_no TEXT NOT NULL, judge_no TEXT NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_dry_store_dried_pile
  ON dry_store(pile_no) WHERE status='已干仓';
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
