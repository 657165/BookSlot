"""一次性返回全部业务表，供前端启动时同步内存缓存。

前端 11 个页面的 computed 全部依赖同步的 db().t_xxx 读取；本接口让前端
在 App.onLaunch 阶段一次拉取全部 12 张表，之后写操作走各自的 REST 端点，
每次写成功后再调用本接口刷新，彻底替代原来的 localStorage 数据源。
"""
from __future__ import annotations

from fastapi import APIRouter

from database import connect, rows_to_dicts

router = APIRouter(prefix="", tags=["数据引导"])

# 表名 -> 排序子句（与前端原本地种子展示顺序保持一致）
TABLES = [
    ("t_campus", "sort_no, campus_id"),
    ("t_department", "campus_id, sort_no"),
    ("t_doctor", "doctor_id"),
    ("t_schedule", "visit_date, visit_period, doctor_id"),
    ("t_slot", "schedule_id, slot_no"),
    ("t_patient", "create_time, patient_id"),
    ("t_patient_card", "patient_id"),
    ("t_appointment", "appoint_time DESC"),
    ("t_cancel_record", "apply_time DESC"),
    ("t_payment", "create_time DESC, pay_id"),
    ("t_notification", "create_time DESC, msg_id"),
    ("t_operation_log", "log_id DESC"),
]


@router.get("/bootstrap")
def bootstrap():
    conn = connect()
    try:
        data = {
            table: rows_to_dicts(
                conn.execute(f"SELECT * FROM {table} ORDER BY {order}").fetchall()
            )
            for table, order in TABLES
        }
        # 前端 store.currentPatient() 需要一个默认就诊人；取账号下最早创建的本人。
        me = conn.execute(
            "SELECT patient_id FROM t_patient WHERE relation='1' ORDER BY create_time LIMIT 1"
        ).fetchone()
        data["currentPatientId"] = me["patient_id"] if me else ""
        return data
    finally:
        conn.close()
