"""SQLite 连接、初始化与事务工具。

所有写事务统一走 transaction()，使用 BEGIN IMMEDIATE 抢占写锁，
配合 t_schedule.version 乐观锁实现文档 4.2 的防超卖逻辑。
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("ZJU1_DB_PATH", str(BASE_DIR / "hospital.db")))
SCHEMA_PATH = BASE_DIR / "schema.sql"

# 反向依赖顺序，force 重建时 DROP 用
DROP_ORDER = [
    "t_operation_log", "t_notification", "t_payment", "t_cancel_record",
    "t_appointment", "t_slot", "t_schedule", "t_patient_card",
    "t_account_patient", "t_account", "t_patient",
    "t_admin", "t_doctor", "t_department", "t_campus",
]


def now_iso() -> str:
    """与前端 new Date().toISOString() 对齐的 UTC ISO 字符串。"""
    return datetime.utcnow().isoformat(timespec="milliseconds") + "Z"


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection):
    """显式写事务：进入时 BEGIN IMMEDIATE，异常回滚，正常提交。"""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    else:
        conn.commit()


def init_db(force: bool = False) -> None:
    """建库；force=True 时先清空业务表再重建。

    注意：t_slot.appointment_id ↔ t_appointment.slot_id 是循环外键，
    DROP 时必须临时关闭外键约束，否则 IntegrityError。
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        if force:
            conn.execute("PRAGMA foreign_keys = OFF")
            for table in DROP_ORDER:
                conn.execute(f"DROP TABLE IF EXISTS {table}")
            conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]
