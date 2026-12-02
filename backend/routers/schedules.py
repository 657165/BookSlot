"""排班与号源查询（P1 核心）：列表页只读 t_schedule 汇总，下单前单独取 version。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from database import connect, rows_to_dicts
from services import expire_unpaid_appointments

router = APIRouter(prefix="", tags=["排班与号源"])


@router.get("/schedules")
def list_schedules(
    campus_id: str | None = Query(None),
    dept_id: str | None = Query(None),
    doctor_id: str | None = Query(None),
    visit_date: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
):
    sql = """SELECT s.*, d.doctor_name, d.title, dp.dept_name, c.campus_name
             FROM t_schedule s
             JOIN t_doctor d ON s.doctor_id=d.doctor_id
             JOIN t_department dp ON s.dept_id=dp.dept_id
             JOIN t_campus c ON s.campus_id=c.campus_id
             WHERE 1=1"""
    args: list = []
    for col, val in [
        ("s.campus_id", campus_id), ("s.dept_id", dept_id),
        ("s.doctor_id", doctor_id), ("s.visit_date", visit_date),
    ]:
        if val:
            sql += f" AND {col}=?"
            args.append(val)
    if date_from:
        sql += " AND s.visit_date>=?"
        args.append(date_from)
    if date_to:
        sql += " AND s.visit_date<=?"
        args.append(date_to)
    sql += " ORDER BY s.visit_date, s.visit_period, s.doctor_id"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.get("/schedules/{schedule_id}")
def get_schedule(schedule_id: str):
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)).fetchone()
        if not row:
            raise HTTPException(404, "排班不存在")
        return dict(row)
    finally:
        conn.close()


@router.get("/slots")
def list_slots(schedule_id: str = Query(...), only_available: bool = Query(False)):
    # 惰性校验：先把该排班下超时未支付的预约作废，保证返回的号源状态是真实的。
    # 这样即使后台兜底任务没跑到，用户也永远看不到"假占用"。
    expire_unpaid_appointments(schedule_id=schedule_id)
    sql = "SELECT * FROM t_slot WHERE schedule_id=?"
    args: list = [schedule_id]
    if only_available:
        sql += " AND slot_status='0'"
    sql += " ORDER BY slot_no"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()
