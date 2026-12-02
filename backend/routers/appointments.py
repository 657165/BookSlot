"""预约与取消交易端点（P2 / P3）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from database import connect, rows_to_dicts, row_to_dict
from models import BookIn, CancelIn
from services import BizError, book_appointment, cancel_appointment

router = APIRouter(prefix="", tags=["预约与取消"])


@router.post("/appointments", status_code=201)
def create_appointment(body: BookIn):
    try:
        return book_appointment(body.model_dump())
    except BizError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})


@router.get("/appointments")
def list_appointments(
    patient_id: str | None = Query(None),
    status: str | None = Query(None, alias="status"),
):
    sql = """SELECT a.*, d.doctor_name, dp.dept_name, c.campus_name, s.slot_time
             FROM t_appointment a
             JOIN t_doctor d ON a.doctor_id=d.doctor_id
             JOIN t_department dp ON a.dept_id=dp.dept_id
             JOIN t_campus c ON a.campus_id=c.campus_id
             JOIN t_schedule s ON a.schedule_id=s.schedule_id
             WHERE 1=1"""
    args: list = []
    if patient_id:
        sql += " AND a.patient_id=?"
        args.append(patient_id)
    if status is not None:
        sql += " AND a.appoint_status=?"
        args.append(status)
    sql += " ORDER BY a.appoint_time DESC"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.get("/appointments/{appointment_id}")
def get_appointment(appointment_id: str):
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM t_appointment WHERE appointment_id=?", (appointment_id,)).fetchone()
        if not row:
            raise HTTPException(404, "预约记录不存在")
        return dict(row)
    finally:
        conn.close()


@router.post("/appointments/{appointment_id}/cancel")
def cancel(appointment_id: str, body: CancelIn):
    try:
        return cancel_appointment(appointment_id, body.reason)
    except BizError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})


@router.get("/cancel-records")
def list_cancel_records(patient_id: str | None = Query(None)):
    sql = "SELECT * FROM t_cancel_record WHERE 1=1"
    args: list = []
    if patient_id:
        sql += " AND patient_id=?"
        args.append(patient_id)
    sql += " ORDER BY apply_time DESC"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()
