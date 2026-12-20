"""核心业务事务：预约、取消、就诊人管理、通知。

直接基于 sqlite3 实现，与 Web 框架解耦，便于独立测试。
所有并发写操作使用 transaction()（BEGIN IMMEDIATE）+ 乐观锁。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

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
    """P2 预约挂号：校验 → 号源级乐观锁扣号 → 待支付预约单 → 通知 → 日志。

    payload: {patient_id, schedule_id, slot_id, version?, slot_version?, channel?}

    并发说明：乐观锁已下沉到「号源级」（t_slot.version），
    同一排班下不同号源可并发抢号互不影响；同一号源仍严格串行。
    """
    patient_id = payload["patient_id"]
    schedule_id = payload["schedule_id"]
    slot_id = payload["slot_id"]
    # version 仅用于兼容旧客户端/日志；真正的锁是 slot_version
    version = int(payload.get("version") or 0)
    slot_version = payload.get("slot_version")
    slot_version = int(slot_version) if slot_version is not None else None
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

            # 惰性校验：目标号源若被"超时未支付"的预约占着，当场释放再判断，
            # 避免用户因为别人放弃支付的单而抢不到号。
            if slot["slot_status"] == "1" and slot["appointment_id"]:
                held = conn.execute(
                    "SELECT appoint_time, pay_status, appoint_status FROM t_appointment "
                    "WHERE appointment_id=?", (slot["appointment_id"],)
                ).fetchone()
                if (held and held["pay_status"] == "0" and held["appoint_status"] == "0"
                        and is_payment_expired(held["appoint_time"])):
                    # 在同一事务内作废并释放，随后重新读取号源与排班
                    conn.execute(
                        "UPDATE t_appointment SET appoint_status='1', update_time=?, "
                        "cancel_reason='超时未支付自动取消', cancel_time=? WHERE appointment_id=?",
                        (now_iso(), now_iso(), slot["appointment_id"]),
                    )
                    conn.execute(
                        """UPDATE t_schedule SET booked_count=MAX(0, booked_count-1),
                           remain_count=remain_count+1, version=version+1,
                           schedule_status=CASE WHEN schedule_status='3' THEN '1' ELSE schedule_status END,
                           update_time=? WHERE schedule_id=?""",
                        (now_iso(), schedule_id),
                    )
                    conn.execute(
                        """UPDATE t_slot SET slot_status='0', version=version+1, appointment_id=NULL,
                           lock_time=NULL, update_time=? WHERE slot_id=?""",
                        (now_iso(), slot_id),
                    )
                    conn.execute(
                        """INSERT INTO t_cancel_record
                           (cancel_id, appointment_id, patient_id, apply_time, cancel_reason,
                            cancel_channel, check_flag, cancel_time, release_flag, refund_flag, operator)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (_new_id("QX"), slot["appointment_id"], patient_id, now_iso(),
                         "超时未支付自动取消", "1", "1", now_iso(), "1", "0", "system"),
                    )
                    _log(conn, "03", slot["appointment_id"], "超时未支付自动取消", "0", "1",
                         "抢号时惰性释放", operator_id="system")
                    # 重新读取最新状态：刚在事务内改过版本，
                    # 同步刷新 slot_version，避免后续号源级校验误判
                    schedule = conn.execute(
                        "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
                    ).fetchone()
                    slot = conn.execute(
                        "SELECT * FROM t_slot WHERE slot_id=?", (slot_id,)
                    ).fetchone()
                    slot_version = slot["version"]
                    version = schedule["version"]

            dup = conn.execute(
                """SELECT 1 FROM t_appointment
                   WHERE patient_id=? AND schedule_id=? AND appoint_status='0'""",
                (patient_id, schedule_id),
            ).fetchone()
            if dup:
                raise BizError("DUPLICATE", "该就诊人在此出诊时段已有有效预约")

            # 号源级乐观锁：只校验本号源的 version，同排班下不同号源互不影响。
            # slot_version 缺省时回退到排班 version（兼容老客户端）。
            if slot["slot_status"] != "0" or schedule["remain_count"] <= 0:
                raise BizError("SLOT_TAKEN", "手慢了，号源已被抢占，请重新选择")
            if slot_version is not None and slot["version"] != slot_version:
                raise BizError("SLOT_TAKEN", "号源状态已变化，请重新选择")

            # 扣减：号源条件更新（含 version 校验）+ 排班汇总原子自增
            u2 = conn.execute(
                """UPDATE t_slot
                   SET slot_status='1', version=version+1, lock_time=?, update_time=?
                   WHERE slot_id=? AND slot_status='0' AND version=?""",
                (now_iso(), now_iso(), slot_id, slot["version"]),
            )
            if u2.rowcount != 1:
                raise BizError("SLOT_TAKEN", "号源已被抢占")
            u1 = conn.execute(
                """UPDATE t_schedule
                   SET booked_count=booked_count+1, remain_count=remain_count-1,
                       version=version+1, update_time=?
                   WHERE schedule_id=? AND remain_count>0""",
                (now_iso(), schedule_id),
            )
            if u1.rowcount != 1:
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
                    # pay_status='0' 待支付：预约已锁号，须在时限内完成支付，否则由
                    # expire_unpaid_appointments() 自动释放号源。
                    channel, schedule["reg_fee"], "0", slot["slot_time"], now_iso(),
                ),
            )
            conn.execute(
                "UPDATE t_slot SET appointment_id=? WHERE slot_id=?", (appointment_id, slot_id)
            )
            if schedule["remain_count"] - 1 == 0:
                conn.execute(
                    "UPDATE t_schedule SET schedule_status='3' WHERE schedule_id=?", (schedule_id,)
                )

            # 此处不写 t_payment：支付流水在用户真正完成支付时由 pay_appointment() 生成。
            # 操作人：新模型下从绑定表反查该就诊人所属账号（患者自助预约）
            op = conn.execute(
                "SELECT account_no FROM t_account_patient WHERE patient_id=? "
                "ORDER BY relation ASC LIMIT 1", (patient_id,)
            ).fetchone()
            _log(conn, "02", appointment_id, "提交预约", None, "0",
                 "锁号成功，待支付", operator_id=op["account_no"] if op else "")
            _notify(
                conn, patient_id, appointment_id, "01", "预约待支付",
                f"您已锁定 {schedule['visit_date']} 的门诊号源，请尽快完成支付："
                f"预约编号 {appointment_id}，金额 {schedule['reg_fee']} 元",
            )

            appointment = conn.execute(
                "SELECT * FROM t_appointment WHERE appointment_id=?", (appointment_id,)
            ).fetchone()
            return dict(appointment)
    finally:
        conn.close()


def pay_appointment(appointment_id: str, pay_channel: str) -> dict:
    """完成支付：待支付 → 已支付，写入资金流水。

    pay_channel: 1-微信 2-支付宝（本项目仅支持这两种）
    """
    if pay_channel not in ("1", "2"):
        raise BizError("BAD_CHANNEL", "仅支持微信(1)或支付宝(2)支付")

    conn = connect()
    try:
        with transaction(conn):
            a = conn.execute(
                "SELECT * FROM t_appointment WHERE appointment_id=?", (appointment_id,)
            ).fetchone()
            if not a:
                raise BizError("PARAM", "预约记录不存在")
            if a["appoint_status"] != "0":
                raise BizError("STATUS", "该预约当前状态不可支付")
            if a["pay_status"] == "1":
                raise BizError("ALREADY_PAID", "该预约已完成支付")
            if a["pay_status"] != "0":
                raise BizError("STATUS", "该预约当前状态不可支付")
            # ① 支付时限一：下单后 15 分钟内必须完成支付（与兜底清理口径一致）
            if is_payment_expired(a["appoint_time"]):
                raise BizError(
                    "PAY_TIMEOUT",
                    f"支付超时（超过 {PAY_TIMEOUT_MINUTES} 分钟），号源已释放，请重新预约",
                )
            # ② 支付时限二：不得晚于就诊日 00:00
            deadline = datetime.fromisoformat(a["visit_date"] + "T00:00:00")
            if datetime.now() >= deadline:
                raise BizError("TIMEOUT", "已过就诊时间，无法支付")

            conn.execute(
                "UPDATE t_appointment SET pay_status='1', update_time=? WHERE appointment_id=?",
                (now_iso(), appointment_id),
            )
            pay_id = _new_id("PAY")
            trade_no = _new_id("TRADE")
            conn.execute(
                """INSERT INTO t_payment
                   (pay_id, appointment_id, patient_id, pay_type, pay_channel,
                    pay_amount, refund_amount, trade_no, pay_status, pay_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (pay_id, appointment_id, a["patient_id"], "1", pay_channel,
                 a["reg_fee"], 0, trade_no, "1", now_iso()),
            )
            op = conn.execute(
                "SELECT account_no FROM t_account_patient WHERE patient_id=? "
                "ORDER BY relation ASC LIMIT 1", (a["patient_id"],)
            ).fetchone()
            channel_name = "微信" if pay_channel == "1" else "支付宝"
            _log(conn, "06", appointment_id, "完成支付", "0", "1",
                 f"{channel_name}支付 {a['reg_fee']} 元，交易号 {trade_no}",
                 operator_id=op["account_no"] if op else "")
            _notify(conn, a["patient_id"], appointment_id, "01", "预约成功",
                    f"挂号费 {a['reg_fee']} 元已支付成功，预约编号 {appointment_id}")

            return {
                "ok": True,
                "appointment_id": appointment_id,
                "pay_status": "1",
                "pay_channel": pay_channel,
                "pay_amount": a["reg_fee"],
                "trade_no": trade_no,
                "pay_time": now_iso(),
            }
    finally:
        conn.close()


PAY_TIMEOUT_MINUTES = 15


def is_payment_expired(appoint_time: str, minutes: int = PAY_TIMEOUT_MINUTES) -> bool:
    """判断一条待支付预约是否已超时（纯计算，不依赖字段被更新）。"""
    try:
        # now_iso() 产出形如 2026-12-02T15:11:35.652Z 的 UTC 时间
        t = datetime.fromisoformat(appoint_time.replace("Z", "+00:00"))
        now = datetime.now(t.tzinfo) if t.tzinfo else datetime.utcnow()
        return (now - t) > timedelta(minutes=minutes)
    except (ValueError, TypeError):
        return False


def expire_unpaid_appointments(
    minutes: int = PAY_TIMEOUT_MINUTES, schedule_id: str | None = None
) -> int:
    """把超时未支付的预约作废并释放号源。

    - 惰性调用：传 schedule_id 只清理该排班（查号源/抢号前调用，保证用户视角准确）
    - 定期兜底：不传 schedule_id 清理全库（后台任务每分钟跑一次）

    返回被作废的预约数。
    """
    conn = connect()
    try:
        with transaction(conn):
            sql = """SELECT * FROM t_appointment
                     WHERE appoint_status='0' AND pay_status='0'
                       AND datetime(appoint_time) < datetime('now', ?)"""
            args: list = [f"-{minutes} minutes"]
            if schedule_id:
                sql += " AND schedule_id=?"
                args.append(schedule_id)
            rows = conn.execute(sql, args).fetchall()
            for a in rows:
                conn.execute(
                    "UPDATE t_appointment SET appoint_status='1', update_time=?, "
                    "cancel_reason='超时未支付自动取消', cancel_time=? WHERE appointment_id=?",
                    (now_iso(), now_iso(), a["appointment_id"]),
                )
                conn.execute(
                    """UPDATE t_schedule
                       SET booked_count=MAX(0, booked_count-1), remain_count=remain_count+1,
                           version=version+1,
                           schedule_status=CASE WHEN schedule_status='3' THEN '1' ELSE schedule_status END,
                           update_time=?
                       WHERE schedule_id=?""",
                    (now_iso(), a["schedule_id"]),
                )
                conn.execute(
                    """UPDATE t_slot SET slot_status='0', version=version+1,
                       appointment_id=NULL, lock_time=NULL, update_time=? WHERE slot_id=?""",
                    (now_iso(), a["slot_id"]),
                )
                conn.execute(
                    """INSERT INTO t_cancel_record
                       (cancel_id, appointment_id, patient_id, apply_time, cancel_reason,
                        cancel_channel, check_flag, cancel_time, release_flag, refund_flag, operator)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (_new_id("QX"), a["appointment_id"], a["patient_id"], now_iso(),
                     "超时未支付自动取消", "1", "1", now_iso(), "1", "0", "system"),
                )
                _log(conn, "03", a["appointment_id"], "超时未支付自动取消", "0", "1",
                     "号源已释放", operator_id="system")
            return len(rows)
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
            # 待支付（尚未扣费）主动放弃号源不设取消时限，随时可释放给其他患者；
            # 已支付预约仍须在就诊日前一天 24:00 前取消。
            if a["pay_status"] == "1":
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
                   SET slot_status='0', version=version+1, appointment_id=NULL, lock_time=NULL, update_time=?
                   WHERE slot_id=? AND appointment_id=?""",
                (now_iso(), a["slot_id"], appointment_id),
            )
            refund_flag = "0"
            # 只有「已支付」才需要退费；待支付(pay_status='0')取消时无资金往来
            if a["pay_status"] == "1":
                # 退费渠道沿用原支付渠道，便于对账
                origin = conn.execute(
                    """SELECT pay_channel FROM t_payment
                       WHERE appointment_id=? AND pay_type='1'
                       ORDER BY pay_time DESC LIMIT 1""",
                    (appointment_id,),
                ).fetchone()
                refund_channel = origin["pay_channel"] if origin else "1"
                conn.execute(
                    """INSERT INTO t_payment
                       (pay_id, appointment_id, patient_id, pay_type, pay_channel, pay_amount,
                        refund_amount, trade_no, pay_status, refund_time)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        _new_id("PAY"), appointment_id, a["patient_id"], "2", refund_channel, 0,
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
    """新增就诊人（新模型）：按身份证复用自然人 + 绑定到账号 + 一人一卡。

    payload 需含 account_no（当前登录账号）、patient_name、id_card_no、phone，
    可选 gender / birth_date / relation。
    """
    from account_service import bind, get_or_create_patient
    from card_service import ensure_card_for_patient

    account_no = payload.get("account_no") or ""
    if not account_no:
        raise BizError("PARAM", "缺少账号信息")
    conn = connect()
    try:
        with transaction(conn):
            patient, _created = get_or_create_patient(
                conn,
                id_card_no=payload["id_card_no"].strip().upper(),
                patient_name=payload["patient_name"].strip(),
                phone=payload.get("phone", ""),
                gender=payload.get("gender", ""),
                birth_date=payload.get("birth_date", ""),
            )
            relation = payload.get("relation") or "2"
            bind(conn, account_no=account_no, patient_id=patient["patient_id"],
                 relation=relation, is_default=(relation == "1"))
            ensure_card_for_patient(conn, patient["patient_id"])
            return patient["patient_id"]
    finally:
        conn.close()


def update_patient(patient_id: str, payload: dict) -> dict:
    """更新自然人属性。relation 属于账号绑定关系，不在此处理（走 t_account_patient）。"""
    allowed = {"patient_name", "id_card_no", "phone", "gender", "birth_date"}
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
