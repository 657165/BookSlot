"""就诊卡服务：卡号生成、按身份证发卡/绑定。

业务规则（与用户确认）：
- 一人仅一张就诊卡，卡按身份证归属，`t_patient_card.patient_id` 唯一。
- 卡号规则：KA + 院区码(2) + 日期(YYYYMMDD) + 6 位流水，如 ``KAQY20261202000001``。
- 发卡幂等：已有卡直接返回（绑定），无卡才创建。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from database import connect, now_iso, transaction


class CardError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _next_card_no(conn: sqlite3.Connection, campus_code: str = "QY") -> str:
    """生成 KAQY20261202 + 6位流水，流水在当天内自增且唯一。"""
    day = datetime.now().strftime("%Y%m%d")
    prefix = f"KA{campus_code}{day}"
    row = conn.execute(
        "SELECT card_no FROM t_patient_card WHERE card_no LIKE ? ORDER BY card_no DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    seq = int(row["card_no"][-6:]) + 1 if row else 1
    # 极端情况下并发撞号，向后找空位
    while conn.execute(
        "SELECT 1 FROM t_patient_card WHERE card_no=?", (f"{prefix}{seq:06d}",)
    ).fetchone():
        seq += 1
    return f"{prefix}{seq:06d}"


def ensure_card_for_patient(
    conn: sqlite3.Connection, patient_id: str, *, campus_id: str | None = None
) -> dict:
    """按患者发卡：已有则直接返回（幂等绑定），无则创建。调用方负责事务。"""
    exist = conn.execute(
        "SELECT * FROM t_patient_card WHERE patient_id=?", (patient_id,)
    ).fetchone()
    if exist:
        return dict(exist)

    campus = conn.execute(
        "SELECT campus_id FROM t_campus WHERE campus_id=?", (campus_id,)
    ).fetchone() if campus_id else None
    final_campus = campus["campus_id"] if campus else None
    campus_code = (final_campus or "QY")[:2].upper()

    card_no = _next_card_no(conn, campus_code)
    ts = now_iso()
    conn.execute(
        """INSERT INTO t_patient_card
           (card_id, card_no, patient_id, card_type, campus_id, balance,
            card_status, bind_time, create_time)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (card_no, card_no, patient_id, "1", final_campus, 0, "1", ts, ts),
    )
    return dict(conn.execute(
        "SELECT * FROM t_patient_card WHERE card_no=?", (card_no,)
    ).fetchone())


def ensure_card_standalone(patient_id: str, campus_id: str | None = None) -> dict:
    """独立事务版本，供路由直接调用。"""
    conn = connect()
    try:
        with transaction(conn):
            return ensure_card_for_patient(conn, patient_id, campus_id=campus_id)
    finally:
        conn.close()
