"""修复迁移遗留的悬空外键：t_appointment / t_cancel_record / t_payment / t_notification
的 patient_id（及 t_appointment.card_id）仍指向已删除的 t_patient_old / t_patient_card_old。

做法：关闭外键 → 用新结构重建这 4 张表（保留全部数据）→ 删旧 → 开启外键并校验。
"""
from __future__ import annotations

import shutil
import sys
from datetime import datetime

from database import DB_PATH, connect, now_iso, transaction


def dangling_tables(conn) -> list[str]:
    out = []
    for (name,) in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 't_%'"
    ).fetchall():
        for r in conn.execute(f"PRAGMA foreign_key_list({name})").fetchall():
            if "_old" in (r["table"] or ""):
                out.append(name)
                break
    return out


SCHEMAS = {
    "t_appointment": """
        CREATE TABLE t_appointment (
          appointment_id  TEXT PRIMARY KEY,
          patient_id      TEXT NOT NULL REFERENCES t_patient(patient_id),
          card_id         TEXT REFERENCES t_patient_card(card_id),
          campus_id       TEXT NOT NULL REFERENCES t_campus(campus_id),
          dept_id         TEXT NOT NULL REFERENCES t_department(dept_id),
          doctor_id       TEXT NOT NULL REFERENCES t_doctor(doctor_id),
          schedule_id     TEXT NOT NULL REFERENCES t_schedule(schedule_id),
          slot_id         TEXT NOT NULL REFERENCES t_slot(slot_id),
          slot_no         INTEGER NOT NULL,
          visit_date      TEXT NOT NULL,
          visit_period    TEXT NOT NULL,
          visit_type      TEXT NOT NULL DEFAULT '1',
          appoint_status  TEXT NOT NULL DEFAULT '0',
          appoint_time    TEXT NOT NULL,
          channel         TEXT NOT NULL DEFAULT '1',
          reg_fee         NUMERIC NOT NULL DEFAULT 0,
          pay_status      TEXT NOT NULL DEFAULT '0',
          slot_time       TEXT,
          cancel_reason   TEXT,
          cancel_time     TEXT,
          create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          update_time     TEXT
        )""",
    "t_cancel_record": """
        CREATE TABLE t_cancel_record (
          cancel_id      TEXT PRIMARY KEY,
          appointment_id TEXT NOT NULL REFERENCES t_appointment(appointment_id),
          patient_id     TEXT NOT NULL REFERENCES t_patient(patient_id),
          apply_time     TEXT NOT NULL,
          cancel_reason  TEXT,
          cancel_channel TEXT NOT NULL DEFAULT '1',
          check_flag     TEXT NOT NULL DEFAULT '1',
          fail_reason    TEXT,
          cancel_time    TEXT,
          release_flag   TEXT NOT NULL DEFAULT '0',
          refund_flag    TEXT NOT NULL DEFAULT '0',
          operator       TEXT,
          create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
    "t_payment": """
        CREATE TABLE t_payment (
          pay_id         TEXT PRIMARY KEY,
          appointment_id TEXT NOT NULL REFERENCES t_appointment(appointment_id),
          patient_id     TEXT NOT NULL REFERENCES t_patient(patient_id),
          pay_type       TEXT NOT NULL,
          pay_channel    TEXT NOT NULL DEFAULT '1',
          pay_amount     NUMERIC NOT NULL DEFAULT 0,
          refund_amount  NUMERIC NOT NULL DEFAULT 0,
          trade_no       TEXT UNIQUE,
          pay_status     TEXT NOT NULL DEFAULT '0',
          pay_time       TEXT,
          refund_time    TEXT,
          create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
    "t_notification": """
        CREATE TABLE t_notification (
          msg_id         TEXT PRIMARY KEY,
          patient_id     TEXT NOT NULL REFERENCES t_patient(patient_id),
          appointment_id TEXT REFERENCES t_appointment(appointment_id),
          msg_type       TEXT NOT NULL,
          channel        TEXT NOT NULL DEFAULT '1',
          title          TEXT NOT NULL,
          content        TEXT NOT NULL,
          send_status    TEXT NOT NULL DEFAULT '1',
          send_time      TEXT,
          read_flag      TEXT NOT NULL DEFAULT '0',
          create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
}

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_appointment_patient ON t_appointment(patient_id, appoint_time DESC)",
    "CREATE INDEX IF NOT EXISTS idx_appointment_schedule ON t_appointment(schedule_id, appoint_status)",
    "CREATE INDEX IF NOT EXISTS idx_appointment_status ON t_appointment(appoint_status, visit_date)",
    "CREATE INDEX IF NOT EXISTS idx_cancel_appointment ON t_cancel_record(appointment_id)",
    "CREATE INDEX IF NOT EXISTS idx_payment_appointment ON t_payment(appointment_id)",
    "CREATE INDEX IF NOT EXISTS idx_notification_patient ON t_notification(patient_id, create_time DESC)",
]

# 依赖顺序：先 appointment，再引用它的三张
ORDER = ["t_appointment", "t_cancel_record", "t_payment", "t_notification"]


def fix() -> dict:
    conn = connect()
    try:
        bad = dangling_tables(conn)
        if not bad:
            print("[fix] 无悬空外键，无需修复")
            return {"fixed": []}

        print(f"[fix] 发现悬空外键的表: {bad}")
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        bak = DB_PATH.with_name(f"hospital.db.prefix-{ts}")
        shutil.copy2(DB_PATH, bak)
        print(f"[fix] 已备份 → {bak.name}")

        conn.execute("PRAGMA foreign_keys = OFF")
        with transaction(conn):
            for table in ORDER:
                if table not in bad:
                    continue
                rows = [dict(r) for r in conn.execute(f"SELECT * FROM {table}").fetchall()]
                conn.execute(f"ALTER TABLE {table} RENAME TO {table}_broken")
                conn.execute(SCHEMAS[table])
                if rows:
                    cols = list(rows[0].keys())
                    ph = ",".join("?" * len(cols))
                    conn.executemany(
                        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({ph})",
                        [tuple(r[c] for c in cols) for r in rows],
                    )
                conn.execute(f"DROP TABLE {table}_broken")
                print(f"[fix] {table} 重建完成，迁回 {len(rows)} 行")

            for sql in INDEXES:
                conn.execute(sql)

        conn.execute("PRAGMA foreign_keys = ON")
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        remaining = dangling_tables(conn)
        return {
            "fixed": [t for t in ORDER if t in bad],
            "fk_violations": len(fk),
            "still_dangling": remaining,
            "backup": bak.name,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    r = fix()
    print("result:", r)
    if r.get("still_dangling"):
        print("!! 仍有悬空外键:", r["still_dangling"])
        sys.exit(1)
    print("FIX DONE")
