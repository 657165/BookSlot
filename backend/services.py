"""核心业务事务：预约、取消、就诊人管理、通知。

直接基于 sqlite3 实现，与 Web 框架解耦，便于独立测试。
所有并发写操作使用 transaction()（BEGIN IMMEDIATE）+ 乐观锁。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from database import connect, now_iso, transaction


class BizError(Exception):
    """业务异常，携带前端可识别的 code。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _new_id(prefix: str) -> str:
    return f"{prefix}{int(datetime.utcnow().timestamp() * 1000)}"


def _log(conn: sqlite3.Connection, biz_type: str, biz_id: str, operation: str,
         before: str | None, after: str | None, remark: str = "",
         operator_id: str = "18800006362") -> None:
    conn.execute(
        """INSERT INTO t_operation_log
           (biz_type, biz_id, operator_id, operator_role, operation, before_status, after_status, op_time, remark)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (biz_type, biz_id, operator_id, "1", operation, before, after, now_iso(), remark),
    )


def _notify(conn: sqlite3.Connection, patient_id: str, appointment_id: str | None,
            msg_type: str, title: str, content: str) -> None:
    conn.execute(
        """INSERT INTO t_notification
           (msg_id, patient_id, appointment_id, msg_type, channel, title, content, send_status, send_time, read_flag)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (_new_id("MSG"), patient_id, appointment_id, msg_type, "1", title, content, "1", now_iso(), "0"),
    )


def book_appointment(payload: dict) -> dict:
    """P2 预约挂号：校验 → 乐观锁扣号 → 生成预约单 → 支付流水 → 通知 → 日志。

    payload: {patient_id, schedule_id, slot_id, version, channel?}
    """
    patient_id = payload["patient_id"]
    schedule_id = payload["schedule_id"]
    slot_id = payload["slot_id"]
    version = int(payload["version"])
    channel = payload.get("channel", "1")

    conn = connect()
    try:
        with transaction(conn):
            patient = conn.execute(
                "SELECT * FROM t_patient WHERE patient_id=?", (patient_id,)
            ).fetchone()
            if not patient:
                raise BizError("PARAM", "就诊人不存在")
            if patient["patient_status"] != "1":
                raise BizError("PATIENT_FROZEN", "该就诊人账户已被冻结")

            schedule = conn.execute(
                "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
            ).fetchone()
            slot = conn.execute(
                "SELECT * FROM t_slot WHERE slot_id=? AND schedule_id=?", (slot_id, schedule_id)
            ).fetchone()
            if not schedule or not slot:
                raise BizError("PARAM", "排班或号源不存在")

            dup = conn.execute(
                """SELECT 1 FROM t_appointment
                   WHERE patient_id=? AND schedule_id=? AND appoint_status='0'""",
                (patient_id, schedule_id),
            ).fetchone()
            if dup:
                raise BizError("DUPLICATE", "该就诊人在此出诊时段已有有效预约")

            if schedule["version"] != version or schedule["remain_count"] <= 0 or slot["slot_status"] != "0":
                raise BizError("SLOT_TAKEN", "手慢了，号源已被抢占，请重新选择")

            # 乐观锁扣减：两条 UPDATE 的 rowcount 都必须为 1
            u1 = conn.execute(
                """UPDATE t_schedule
                   SET booked_count=booked_count+1, remain_count=remain_count-1,
                       version=version+1, update_time=?
                   WHERE schedule_id=? AND remain_count>0 AND version=?""",
                (now_iso(), schedule_id, version),
            )
            if u1.rowcount != 1:
                raise BizError("SLOT_TAKEN", "号源已被抢占")
            u2 = conn.execute(
                """UPDATE t_slot SET slot_status='1', lock_time=?, update_time=?
                   WHERE slot_id=? AND slot_status='0'""",
                (now_iso(), now_iso(), slot_id),
            )
            if u2.rowcount != 1:
                raise BizError("SLOT_TAKEN", "号源已被抢占")

            appointment_id = _new_id("YY")
            card = conn.execute(
                "SELECT card_id FROM t_patient_card WHERE patient_id=? LIMIT 1", (patient_id,)
            ).fetchone()
            conn.execute(
                """INSERT INTO t_appointment
                   (appointment_id, patient_id, card_id, campus_id, dept_id, doctor_id,
                    schedule_id, slot_id, slot_no, visit_date, visit_period, visit_type,
                    appoint_status, appoint_time, channel, reg_fee, pay_status, slot_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    appointment_id, patient_id, card["card_id"] if card else None,
                    schedule["campus_id"], schedule["dept_id"], schedule["doctor_id"],
                    schedule_id, slot_id, slot["slot_no"], schedule["visit_date"],
                    schedule["visit_period"], schedule["visit_type"], "0", now_iso(),
                    channel, schedule["reg_fee"], "3", slot["slot_time"], now_iso(),
                ),
            )
            conn.execute(
                "UPDATE t_slot SET appointment_id=? WHERE slot_id=?", (appointment_id, slot_id)
            )
            if schedule["remain_count"] - 1 == 0:
                conn.execute(
                    "UPDATE t_schedule SET schedule_status='3' WHERE schedule_id=?", (schedule_id,)
                )

            # 演示：pay_status=3 无需支付，仍保留一条支付流水以对账
            conn.execute(
                """INSERT INTO t_payment
                   (pay_id, appointment_id, patient_id, pay_type, pay_channel, pay_amount,
                    refund_amount, trade_no, pay_status, pay_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    _new_id("PAY"), appointment_id, patient_id, "1", "3",
                    schedule["reg_fee"], 0, _new_id("TRADE"), "1", now_iso(),
                ),
            )
            _log(conn, "02", appointment_id, "提交预约", None, "0",
                 "锁号成功", operator_id=patient["account_no"])
            _notify(
                conn, patient_id, appointment_id, "01", "预约成功",
                f"您已成功预约 {schedule['visit_date']} 的门诊，预约编号 {appointment_id}",
            )

            appointment = conn.execute(
                "SELECT * FROM t_appointment WHERE appointment_id=?", (appointment_id,)
            ).fetchone()
            return dict(appointment)
    finally:
        conn.close()


def cancel_appointment(appointment_id: str, reason: str = "") -> dict:
    """P3 取消预约：时限校验 → 状态流转 → 号源回补 → 取消记录 → 通知 → 日志。"""
    conn = connect()
    try:
        with transaction(conn):
            a = conn.execute(
                "SELECT * FROM t_appointment WHERE appointment_id=?", (appointment_id,)
            ).fetchone()
            if not a:
                raise BizError("PARAM", "预约记录不存在")
            if a["appoint_status"] != "0":
                raise BizError("STATUS", "该预约当前状态不可取消")
            deadline = datetime.fromisoformat(a["visit_date"] + "T00:00:00")
            if datetime.now() >= deadline:
                raise BizError("TIMEOUT", "已超过就诊日前一天24:00的取消时限")

            conn.execute(
                """UPDATE t_appointment
                   SET appoint_status='1', update_time=?, cancel_reason=?, cancel_time=?
                   WHERE appointment_id=?""",
                (now_iso(), reason, now_iso(), appointment_id),
            )
            conn.execute(
                """UPDATE t_schedule
                   SET booked_count=MAX(0, booked_count-1), remain_count=remain_count+1,
                       version=version+1, schedule_status=CASE WHEN schedule_status='3' THEN '1' ELSE schedule_status END,
                       update_time=?
                   WHERE schedule_id=?""",
                (now_iso(), a["schedule_id"]),
            )
            conn.execute(
                """UPDATE t_slot
                   SET slot_status='0', appointment_id=NULL, lock_time=NULL, update_time=?
                   WHERE slot_id=? AND appointment_id=?""",
                (now_iso(), a["slot_id"], appointment_id),
            )
            refund_flag = "0"
            if a["pay_status"] == "1":
                conn.execute(
                    """INSERT INTO t_payment
                       (pay_id, appointment_id, patient_id, pay_type, pay_channel, pay_amount,
                        refund_amount, trade_no, pay_status, refund_time)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        _new_id("PAY"), appointment_id, a["patient_id"], "2", "3", 0,
                        a["reg_fee"], _new_id("REFUND"), "3", now_iso(),
                    ),
                )
                conn.execute(
                    "UPDATE t_appointment SET pay_status='2' WHERE appointment_id=?", (appointment_id,)
                )
                refund_flag = "1"

            conn.execute(
                """INSERT INTO t_cancel_record
                   (cancel_id, appointment_id, patient_id, apply_time, cancel_reason,
                    cancel_channel, check_flag, cancel_time, release_flag, refund_flag, operator)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    _new_id("QX"), appointment_id, a["patient_id"], now_iso(), reason,
                    "1", "1", now_iso(), "1", refund_flag, a["patient_id"],
                ),
            )
            _log(conn, "03", appointment_id, "取消预约", "0", "1",
                 f"号源已回补，原因：{reason or '未填写'}", operator_id=a["patient_id"])
            _notify(conn, a["patient_id"], appointment_id, "02", "取消成功",
                    f"预约 {appointment_id} 已取消，号源已回补")
            return {"ok": True, "appointment_id": appointment_id}
    finally:
        conn.close()


def add_patient(payload: dict) -> str:
    patient_id = _new_id("P")
    conn = connect()
    try:
        with transaction(conn):
            conn.execute(
                """INSERT INTO t_patient
                   (patient_id, account_no, patient_name, id_card_no, phone, gender,
                    birth_date, relation, pwd_hash, patient_status, create_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    patient_id, payload.get("account_no", "18800006362"),
                    payload["patient_name"], payload["id_card_no"], payload["phone"],
                    payload.get("gender", "1"), payload.get("birth_date", ""),
                    payload.get("relation", "2"), "", "1", now_iso(),
                ),
            )
            conn.execute(
                """INSERT INTO t_patient_card
                   (card_id, card_no, patient_id, card_type, campus_id, balance, card_status, bind_time)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (_new_id("C"), _new_id("KA"), patient_id, "1", "QY01", 0, "1", now_iso()),
            )
        return patient_id
    finally:
        conn.close()


def update_patient(patient_id: str, payload: dict) -> dict:
    allowed = {"patient_name", "id_card_no", "phone", "gender", "birth_date", "relation"}
    fields = [k for k in payload if k in allowed]
    if not fields:
        raise BizError("PARAM", "没有可更新的字段")
    conn = connect()
    try:
        with transaction(conn):
            conn.execute(
                f"UPDATE t_patient SET {', '.join(k + '=?' for k in fields)} WHERE patient_id=?",
                tuple(payload[k] for k in fields) + (patient_id,),
            )
            row = conn.execute("SELECT * FROM t_patient WHERE patient_id=?", (patient_id,)).fetchone()
            if not row:
                raise BizError("PARAM", "就诊人不存在")
            return dict(row)
    finally:
        conn.close()


def mark_message_read(msg_id: str, read_flag: str = "1") -> bool:
    conn = connect()
    try:
        with transaction(conn):
            cur = conn.execute("UPDATE t_notification SET read_flag=? WHERE msg_id=?", (read_flag, msg_id))
            return cur.rowcount == 1
    finally:
        conn.close()


def mark_all_read(patient_id: str) -> int:
    conn = connect()
    try:
        with transaction(conn):
            cur = conn.execute(
                "UPDATE t_notification SET read_flag='1' WHERE patient_id=?", (patient_id,)
            )
            return cur.rowcount
    finally:
        conn.close()
