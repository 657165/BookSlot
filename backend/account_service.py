"""账号与就诊人绑定服务。

关键语义：
- 账号（t_account）以手机号为主键，身份证唯一 → 一人一号。
- 绑定关系（t_account_patient）承载 relation：同一人在不同账号下关系不同。
- 「本人」判定：该患者身份证 == 账号身份证，binding.relation='1'。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from database import connect, now_iso, transaction


class BindError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _new_patient_id() -> str:
    return f"P{int(datetime.utcnow().timestamp() * 1000)}"


def get_or_create_patient(
    conn: sqlite3.Connection, *, id_card_no: str, patient_name: str,
    phone: str, gender: str = "", birth_date: str = "",
) -> tuple[dict, bool]:
    """按身份证取人；不存在则创建。返回 (patient_row, created)。"""
    row = conn.execute(
        "SELECT * FROM t_patient WHERE id_card_no=?", (id_card_no,)
    ).fetchone()
    if row:
        return dict(row), False
    pid = _new_patient_id()
    conn.execute(
        """INSERT INTO t_patient
           (patient_id, patient_name, id_card_no, phone, gender, birth_date,
            patient_status, create_time)
           VALUES (?,?,?,?,?,?,?,?)""",
        (pid, patient_name, id_card_no, phone, gender, birth_date, "1", now_iso()),
    )
    return dict(conn.execute(
        "SELECT * FROM t_patient WHERE patient_id=?", (pid,)
    ).fetchone()), True


def bind(conn: sqlite3.Connection, *, account_no: str, patient_id: str,
         relation: str = "2", is_default: bool = False) -> None:
    """建立/更新绑定关系。relation='1' 时校验该账号尚无本人。"""
    if relation == "1":
        other = conn.execute(
            """SELECT patient_id FROM t_account_patient
               WHERE account_no=? AND relation='1' AND patient_id<>?""",
            (account_no, patient_id),
        ).fetchone()
        if other:
            raise BindError("SELF_EXISTS", "该账号已有本人就诊人")
    conn.execute(
        """INSERT INTO t_account_patient (account_no, patient_id, relation, is_default, bind_time)
           VALUES (?,?,?,?,?)
           ON CONFLICT(account_no, patient_id)
           DO UPDATE SET relation=excluded.relation""",
        (account_no, patient_id, relation, "1" if is_default else "0", now_iso()),
    )
    if is_default:
        conn.execute(
            "UPDATE t_account_patient SET is_default='0' WHERE account_no=? AND patient_id<>?",
            (account_no, patient_id),
        )


def set_default(conn: sqlite3.Connection, account_no: str, patient_id: str) -> None:
    owned = conn.execute(
        "SELECT 1 FROM t_account_patient WHERE account_no=? AND patient_id=?",
        (account_no, patient_id),
    ).fetchone()
    if not owned:
        raise BindError("FORBIDDEN", "无权设置该就诊人")
    conn.execute(
        "UPDATE t_account_patient SET is_default=CASE WHEN patient_id=? THEN '1' ELSE '0' END "
        "WHERE account_no=?",
        (patient_id, account_no),
    )


def default_patient_id(conn: sqlite3.Connection, account_no: str) -> str:
    row = conn.execute(
        """SELECT patient_id FROM t_account_patient
           WHERE account_no=? ORDER BY is_default DESC, relation ASC, bind_time ASC LIMIT 1""",
        (account_no,),
    ).fetchone()
    return row["patient_id"] if row else ""


def own_patient_ids(conn: sqlite3.Connection, account_no: str) -> set[str]:
    return {
        r["patient_id"]
        for r in conn.execute(
            "SELECT patient_id FROM t_account_patient WHERE account_no=?", (account_no,)
        ).fetchall()
    }
