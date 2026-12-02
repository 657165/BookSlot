"""破坏性迁移：旧模型 → 新模型（t_account / t_account_patient / 一人一卡）。

旧：t_patient(account_no, relation, pwd_hash) + t_patient_card 无 patient 唯一约束
新：t_patient 只存自然人；账号在 t_account；关系在 t_account_patient；一人一卡

用法：
    python migrate_v2.py          # 迁移当前库（自动备份）
    python migrate_v2.py --check  # 只检查不迁移
"""
from __future__ import annotations

import shutil
import sys
from datetime import datetime

from auth import hash_password
from card_service import ensure_card_for_patient
from database import DB_PATH, connect, init_db, now_iso, transaction

BACKUP_DIR = DB_PATH.parent


def _columns(conn, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def check() -> dict:
    conn = connect()
    try:
        cols = _columns(conn, "t_patient")
        has_old = "account_no" in cols
        reports = {
            "has_old_patient_account_col": has_old,
            "has_t_account": bool(conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='t_account'").fetchone()),
            "has_t_account_patient": bool(conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='t_account_patient'").fetchone()),
        }
        if not has_old:
            reports["patients"] = conn.execute("SELECT COUNT(*) FROM t_patient").fetchone()[0]
            reports["accounts"] = conn.execute("SELECT COUNT(*) FROM t_account").fetchone()[0] \
                if reports["has_t_account"] else 0
            reports["bindings"] = conn.execute("SELECT COUNT(*) FROM t_account_patient").fetchone()[0] \
                if reports["has_t_account_patient"] else 0
            reports["cards"] = conn.execute("SELECT COUNT(*) FROM t_patient_card").fetchone()[0]
        return reports
    finally:
        conn.close()


def migrate() -> dict:
    conn = connect()
    try:
        cols = _columns(conn, "t_patient")
        if "account_no" not in cols:
            print("[migrate] t_patient 已是新结构，无需迁移")
            return {"skipped": True}

        # 重建表必须临时关闭外键（改表期间引用会短暂失效）
        conn.execute("PRAGMA foreign_keys = OFF")

        # 1) 读出旧数据
        old_patients = [dict(r) for r in conn.execute(
            "SELECT * FROM t_patient ORDER BY create_time, patient_id").fetchall()]
        old_cards = [dict(r) for r in conn.execute("SELECT * FROM t_patient_card").fetchall()]
        print(f"[migrate] 旧患者 {len(old_patients)} 条，旧就诊卡 {len(old_cards)} 条")

        # 2) 备份
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        bak = BACKUP_DIR / f"hospital.db.premigrate-{ts}"
        shutil.copy2(DB_PATH, bak)
        print(f"[migrate] 已备份 → {bak.name}")

        with transaction(conn):
            # 3) 重建 t_patient / t_patient_card（新结构）
            #    注意：SQLite 的 ALTER RENAME 会把「引用旧表」的外键自动改写成指向 *旧表名*，
            #    因此凡是引用了 t_patient / t_patient_card 的表（appointment / cancel_record /
            #    payment / notification / account_patient）都必须在最后重建，否则会留下
            #    指向已删除表（t_patient_old）的悬空外键，导致后续所有 INSERT 失败。
            for t in ("t_account_patient", "t_appointment", "t_cancel_record",
                      "t_payment", "t_notification"):
                conn.execute(f"DROP TABLE IF EXISTS {t}")
            conn.execute("DROP TABLE IF EXISTS t_patient_old")
            conn.execute("DROP TABLE IF EXISTS t_patient_card_old")
            conn.execute("ALTER TABLE t_patient RENAME TO t_patient_old")
            conn.execute("ALTER TABLE t_patient_card RENAME TO t_patient_card_old")
            conn.execute("""
                CREATE TABLE t_patient (
                  patient_id     TEXT PRIMARY KEY,
                  patient_name   TEXT NOT NULL,
                  id_card_no     TEXT NOT NULL UNIQUE,
                  phone          TEXT NOT NULL,
                  gender         TEXT,
                  birth_date     TEXT,
                  patient_status TEXT NOT NULL DEFAULT '1',
                  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_patient_phone ON t_patient(phone)")
            conn.execute("""
                CREATE TABLE t_patient_card (
                  card_id      TEXT PRIMARY KEY,
                  card_no      TEXT NOT NULL UNIQUE,
                  patient_id   TEXT NOT NULL UNIQUE REFERENCES t_patient(patient_id),
                  card_type    TEXT NOT NULL DEFAULT '1',
                  campus_id    TEXT REFERENCES t_campus(campus_id),
                  balance      NUMERIC NOT NULL DEFAULT 0,
                  card_status  TEXT NOT NULL DEFAULT '1',
                  bind_time    TEXT,
                  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )""")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS t_account (
                  account_no     TEXT PRIMARY KEY,
                  id_card_no     TEXT NOT NULL UNIQUE,
                  pwd_hash       TEXT NOT NULL,
                  account_status TEXT NOT NULL DEFAULT '1',
                  last_login     TEXT,
                  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )""")

            ts_now = now_iso()
            # 4) 迁移患者（按身份证去重；保留最早一条）
            seen: dict[str, str] = {}
            for p in old_patients:
                pid, idno = p["patient_id"], p["id_card_no"]
                if idno in seen:
                    continue
                seen[idno] = pid
                conn.execute(
                    """INSERT OR IGNORE INTO t_patient
                       (patient_id, patient_name, id_card_no, phone, gender,
                        birth_date, patient_status, create_time)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (pid, p["patient_name"], idno, p.get("phone") or "",
                     p.get("gender"), p.get("birth_date"),
                     p.get("patient_status") or "1", p.get("create_time") or ts_now),
                )

            # 5) 迁移账号 + 绑定（旧 t_patient.account_no / relation）
            accounts: dict[str, str] = {}   # account_no -> id_card_no（本人）
            for p in old_patients:
                acct = p.get("account_no")
                if not acct:
                    continue
                if p.get("relation") == "1" and acct not in accounts:
                    accounts[acct] = p["id_card_no"]
                if acct not in accounts:
                    # 没有本人记录时，用第一个就诊人的身份证占位
                    accounts.setdefault(acct, p["id_card_no"])

            for acct, self_id in accounts.items():
                # 找旧库里该账号的密码哈希（本人在 t_patient.pwd_hash）
                pwd = ""
                for p in old_patients:
                    if p.get("account_no") == acct and p.get("pwd_hash"):
                        pwd = p["pwd_hash"]
                        if p.get("relation") == "1":
                            break
                conn.execute(
                    """INSERT OR IGNORE INTO t_account
                       (account_no, id_card_no, pwd_hash, account_status, create_time)
                       VALUES (?,?,?,?,?)""",
                    (acct, self_id, pwd or hash_password("123456"), "1", ts_now),
                )

            # 5b) 绑定表在数据就绪后创建，确保外键指向新 t_patient（不会指向 t_patient_old）
            conn.execute("""
                CREATE TABLE t_account_patient (
                  account_no  TEXT NOT NULL REFERENCES t_account(account_no),
                  patient_id  TEXT NOT NULL REFERENCES t_patient(patient_id),
                  relation    TEXT NOT NULL DEFAULT '2',
                  is_default  TEXT NOT NULL DEFAULT '0',
                  bind_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  PRIMARY KEY (account_no, patient_id)
                )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ap_patient ON t_account_patient(patient_id)")

            for p in old_patients:
                acct = p.get("account_no")
                pid = seen.get(p["id_card_no"])
                if not acct or not pid:
                    continue
                relation = p.get("relation") or "2"
                is_default = "1" if (relation == "1" and
                                     p["id_card_no"] == accounts.get(acct)) else "0"
                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO t_account_patient
                           (account_no, patient_id, relation, is_default, bind_time)
                           VALUES (?,?,?,?,?)""",
                        (acct, pid, relation, is_default, ts_now),
                    )
                except Exception:
                    pass
            # 每个账号保证有且只有一个默认
            for acct in accounts:
                has = conn.execute(
                    "SELECT 1 FROM t_account_patient WHERE account_no=? AND is_default='1'",
                    (acct,)).fetchone()
                if not has:
                    conn.execute(
                        """UPDATE t_account_patient SET is_default='1'
                           WHERE account_no=? AND patient_id=(
                             SELECT patient_id FROM t_account_patient WHERE account_no=?
                             ORDER BY relation ASC, bind_time ASC LIMIT 1)""",
                        (acct, acct))

            # 6) 迁移就诊卡（一人一卡：保留每患者第一张，卡号沿用/重编）
            for c in old_cards:
                pid = c["patient_id"]
                if not conn.execute("SELECT 1 FROM t_patient WHERE patient_id=?", (pid,)).fetchone():
                    continue
                if conn.execute("SELECT 1 FROM t_patient_card WHERE patient_id=?", (pid,)).fetchone():
                    continue
                conn.execute(
                    """INSERT OR IGNORE INTO t_patient_card
                       (card_id, card_no, patient_id, card_type, campus_id, balance,
                        card_status, bind_time, create_time)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (c["card_no"], c["card_no"], pid, c.get("card_type") or "1",
                     c.get("campus_id"), c.get("balance") or 0,
                     c.get("card_status") or "1", c.get("bind_time"), c.get("create_time") or ts_now),
                )
            # 7) 补齐缺失的卡（按新规则生成）
            for pid in set(seen.values()):
                ensure_card_for_patient(conn, pid)

            conn.execute("DROP TABLE t_patient_old")
            conn.execute("DROP TABLE t_patient_card_old")

            # 8) 重建引用 t_patient / t_patient_card 的业务表，消除指向旧表的悬空外键
            #    （数据此时为空：这些表在步骤 3 已 DROP，演示库场景无历史交易需要保留）
            from fix_fk import INDEXES as FK_INDEXES, SCHEMAS as FK_SCHEMAS, ORDER as FK_ORDER
            for t in FK_ORDER:
                conn.execute(FK_SCHEMAS[t])
            for sql in FK_INDEXES:
                conn.execute(sql)

            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ap_self_unique "
                         "ON t_account_patient(account_no) WHERE relation='1'")

        conn.execute("PRAGMA foreign_keys = ON")
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            print(f"[migrate] 警告：外键检查发现 {len(fk)} 处异常: {[dict(r) for r in fk][:5]}")

        return {
            "skipped": False,
            "patients": len(seen),
            "accounts": len(accounts),
            "backup": bak.name,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("check:", check())
    else:
        init_db()
        print("migrate:", migrate())
        print("after:", check())
