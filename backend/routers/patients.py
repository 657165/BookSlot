"""就诊人管理端点。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from database import connect, rows_to_dicts, row_to_dict
from models import PatientIn, PatientUpdate
from services import BizError, add_patient, update_patient

router = APIRouter(prefix="", tags=["患者服务"])


@router.get("/patients")
def list_patients(account_no: str | None = Query(None)):
    sql = "SELECT * FROM t_patient WHERE 1=1"
    args: list = []
    if account_no:
        sql += " AND account_no=?"
        args.append(account_no)
    sql += " ORDER BY create_time"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.get("/patients/{patient_id}")
def get_patient(patient_id: str):
    conn = connect()
    try:
        row = row_to_dict(conn.execute("SELECT * FROM t_patient WHERE patient_id=?", (patient_id,)).fetchone())
        if not row:
            raise HTTPException(404, "就诊人不存在")
        cards = rows_to_dicts(
            conn.execute("SELECT * FROM t_patient_card WHERE patient_id=?", (patient_id,)).fetchall()
        )
        row["cards"] = cards
        return row
    finally:
        conn.close()


@router.post("/patients", status_code=201)
def create_patient(body: PatientIn):
    try:
        pid = add_patient(body.model_dump())
        return {"patient_id": pid}
    except BizError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})
    except Exception as e:
        # 身份证号唯一约束冲突
        if "UNIQUE" in str(e):
            raise HTTPException(409, {"code": "DUPLICATE_ID", "message": "该身份证号已绑定"})
        raise


@router.put("/patients/{patient_id}")
def edit_patient(patient_id: str, body: PatientUpdate):
    try:
        return update_patient(patient_id, body.model_dump(exclude_none=True))
    except BizError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(409, {"code": "DUPLICATE_ID", "message": "该身份证号已绑定"})
        raise


@router.get("/patient-cards")
def list_cards(patient_id: str | None = Query(None)):
    sql = "SELECT * FROM t_patient_card WHERE 1=1"
    args: list = []
    if patient_id:
        sql += " AND patient_id=?"
        args.append(patient_id)
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()
