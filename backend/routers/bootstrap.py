"""一次性返回当前登录账号的业务数据，供前端启动时同步内存缓存。

前端页面的 computed 依赖同步的 db().t_xxx 读取；本接口在登录后一次拉取。

数据隔离（重要）：所有患者相关表按当前 token 的 account_no 过滤，
只返回「本人 + 该账号绑定的家属」，绝不返回其他账号的就诊人、预约、
消息与资金流水。基础数据（院区/科室/医生/排班/号源）为公共数据。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from account_service import default_patient_id, own_patient_ids
from database import connect, rows_to_dicts
from routers.auth import current_user

router = APIRouter(prefix="", tags=["数据引导"])

# 公共基础数据：不含个人隐私，所有登录患者共享
PUBLIC_TABLES = [
    ("t_campus", "sort_no, campus_id"),
    ("t_department", "campus_id, sort_no"),
    ("t_doctor", "doctor_id"),
    ("t_schedule", "visit_date, visit_period, doctor_id"),
    ("t_slot", "schedule_id, slot_no"),
]


@router.get("/bootstrap")
def bootstrap(user: dict = Depends(current_user)):
    account_no = user.get("account_no") or user.get("sub") or ""
    conn = connect()
    try:
        data = {
            table: rows_to_dicts(
                conn.execute(f"SELECT * FROM {table} ORDER BY {order}").fetchall()
            )
            for table, order in PUBLIC_TABLES
        }

        own = own_patient_ids(conn, account_no)
        placeholders = ",".join("?" * len(own)) if own else "''"

        # 就诊人：带 relation / is_default（来自绑定表）+ 就诊卡
        patients = rows_to_dicts(conn.execute(
            """SELECT p.*, ap.relation, ap.is_default
               FROM t_account_patient ap
               JOIN t_patient p ON p.patient_id = ap.patient_id
               WHERE ap.account_no=?
               ORDER BY ap.is_default DESC, ap.relation ASC, ap.bind_time ASC""",
            (account_no,),
        ).fetchall())
        for p in patients:
            card = conn.execute(
                "SELECT * FROM t_patient_card WHERE patient_id=?", (p["patient_id"],)
            ).fetchone()
            p["card"] = dict(card) if card else None
        data["t_patient"] = patients

        data["t_patient_card"] = rows_to_dicts(conn.execute(
            f"SELECT * FROM t_patient_card WHERE patient_id IN ({placeholders}) "
            "ORDER BY patient_id", list(own),
        ).fetchall()) if own else []

        for table, order in [
            ("t_appointment", "appoint_time DESC"),
            ("t_cancel_record", "apply_time DESC"),
            ("t_payment", "create_time DESC, pay_id"),
            ("t_notification", "create_time DESC, msg_id"),
        ]:
            data[table] = rows_to_dicts(conn.execute(
                f"SELECT * FROM {table} WHERE patient_id IN ({placeholders}) "
                f"ORDER BY {order}", list(own),
            ).fetchall()) if own else []

        data["t_operation_log"] = rows_to_dicts(conn.execute(
            "SELECT * FROM t_operation_log WHERE operator_id=? ORDER BY log_id DESC",
            (account_no,),
        ).fetchall())

        data["currentPatientId"] = default_patient_id(conn, account_no)
        return data
    finally:
        conn.close()
