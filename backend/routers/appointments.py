"""预约 / 支付 / 取消交易端点，按登录账号做归属隔离。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from account_service import own_patient_ids
from database import connect, rows_to_dicts, row_to_dict
from models import BookIn, CancelIn
from routers.auth import current_user
from services import BizError, book_appointment, cancel_appointment, pay_appointment

router = APIRouter(prefix="", tags=["预约与支付"])


class PayIn(BaseModel):
    # 1-微信 2-支付宝（本项目仅支持这两种）
    pay_channel: str = Field(..., description="1=微信 2=支付宝")


def _assert_owner(conn, appointment_id: str, account_no: str) -> dict:
    """校验预约归属当前账号；返回预约行。"""
    row = conn.execute(
        "SELECT * FROM t_appointment WHERE appointment_id=?", (appointment_id,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "预约记录不存在")
    own = own_patient_ids(conn, account_no)
    if row["patient_id"] not in own:
        raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权操作该预约"})
    return dict(row)


@router.post("/appointments", status_code=201)
def create_appointment(body: BookIn, user: dict = Depends(current_user)):
    payload = body.model_dump()
    # 只能给自己账号下的就诊人预约，防止拿他人 patient_id 挂号
    conn = connect()
    try:
        own = own_patient_ids(conn, user["account_no"])
    finally:
        conn.close()
    if payload["patient_id"] not in own:
        raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权为该就诊人预约"})
    try:
        return book_appointment(payload)
    except BizError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})


@router.get("/appointments")
def list_appointments(
    patient_id: str | None = Query(None),
    status: str | None = Query(None, alias="status"),
    user: dict = Depends(current_user),
):
    conn = connect()
    try:
        own = own_patient_ids(conn, user["account_no"])
    finally:
        conn.close()
    if patient_id and patient_id not in own:
        raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权查看该就诊人的预约"})
    if not own:
        return []

    # 注意：slot_time 已在 t_appointment 上冗余存储，不能再 JOIN t_schedule 取（该表无此列）
    sql = """SELECT a.*, d.doctor_name, dp.dept_name, c.campus_name
             FROM t_appointment a
             JOIN t_doctor d ON a.doctor_id=d.doctor_id
             JOIN t_department dp ON a.dept_id=dp.dept_id
             JOIN t_campus c ON a.campus_id=c.campus_id
             WHERE a.patient_id IN ({})""".format(",".join("?" * len(own)))
    args: list = list(own)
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
def get_appointment(appointment_id: str, user: dict = Depends(current_user)):
    conn = connect()
    try:
        row = _assert_owner(conn, appointment_id, user["account_no"])
        # 附带该预约的资金流水，便于前端展示支付记录
        row["payments"] = rows_to_dicts(conn.execute(
            "SELECT * FROM t_payment WHERE appointment_id=? ORDER BY create_time",
            (appointment_id,),
        ).fetchall())
        return row
    finally:
        conn.close()


@router.post("/appointments/{appointment_id}/pay")
def pay(appointment_id: str, body: PayIn, user: dict = Depends(current_user)):
    """完成支付：仅支持微信(1) / 支付宝(2)。"""
    conn = connect()
    try:
        _assert_owner(conn, appointment_id, user["account_no"])
    finally:
        conn.close()
    try:
        return pay_appointment(appointment_id, body.pay_channel)
    except BizError as e:
        code = 409 if e.code in ("STATUS", "ALREADY_PAID", "TIMEOUT", "PAY_TIMEOUT") else 400
        raise HTTPException(code, {"code": e.code, "message": e.message})


@router.post("/appointments/{appointment_id}/cancel")
def cancel(appointment_id: str, body: CancelIn, user: dict = Depends(current_user)):
    conn = connect()
    try:
        _assert_owner(conn, appointment_id, user["account_no"])
    finally:
        conn.close()
    try:
        return cancel_appointment(appointment_id, body.reason)
    except BizError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})


@router.get("/cancel-records")
def list_cancel_records(patient_id: str | None = Query(None), user: dict = Depends(current_user)):
    conn = connect()
    try:
        own = own_patient_ids(conn, user["account_no"])
        if patient_id:
            if patient_id not in own:
                raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权查看该记录"})
            return rows_to_dicts(conn.execute(
                "SELECT * FROM t_cancel_record WHERE patient_id=? ORDER BY apply_time DESC",
                (patient_id,),
            ).fetchall())
        if not own:
            return []
        return rows_to_dicts(conn.execute(
            "SELECT * FROM t_cancel_record WHERE patient_id IN ({}) ORDER BY apply_time DESC".format(
                ",".join("?" * len(own))),
            list(own),
        ).fetchall())
    finally:
        conn.close()
