"""院区 / 科室 / 医生只读查询（P1 号源查询的第一级）。"""
from __future__ import annotations

from fastapi import APIRouter, Query

from database import connect, rows_to_dicts, row_to_dict

router = APIRouter(prefix="", tags=["医院主数据"])


@router.get("/campuses")
def list_campuses():
    conn = connect()
    try:
        return rows_to_dicts(
            conn.execute(
                "SELECT * FROM t_campus WHERE status='1' ORDER BY sort_no, campus_id"
            ).fetchall()
        )
    finally:
        conn.close()


@router.get("/campuses/{campus_id}")
def get_campus(campus_id: str):
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM t_campus WHERE campus_id=?", (campus_id,)).fetchone()
        if not row:
            from fastapi import HTTPException
            raise HTTPException(404, "院区不存在")
        return dict(row)
    finally:
        conn.close()


@router.get("/departments")
def list_departments(
    campus_id: str | None = Query(None),
    dept_type: str | None = Query(None),
):
    sql = "SELECT * FROM t_department WHERE dept_status='1'"
    args: list = []
    if campus_id:
        sql += " AND campus_id=?"
        args.append(campus_id)
    if dept_type:
        sql += " AND dept_type=?"
        args.append(dept_type)
    sql += " ORDER BY campus_id, sort_no"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.get("/departments/{dept_id}")
def get_department(dept_id: str):
    conn = connect()
    try:
        return row_to_dict(conn.execute("SELECT * FROM t_department WHERE dept_id=?", (dept_id,)).fetchone())
    finally:
        conn.close()


@router.get("/doctors")
def list_doctors(
    dept_id: str | None = Query(None),
    campus_id: str | None = Query(None),
):
    if campus_id:
        sql = """SELECT d.*, dp.dept_name, dp.campus_id
                 FROM t_doctor d JOIN t_department dp ON d.dept_id=dp.dept_id
                 WHERE d.status='1' AND dp.campus_id=?
                 ORDER BY d.dept_id, d.doctor_id"""
        args: list = [campus_id]
    elif dept_id:
        sql = """SELECT d.*, dp.dept_name, dp.campus_id
                 FROM t_doctor d JOIN t_department dp ON d.dept_id=dp.dept_id
                 WHERE d.status='1' AND d.dept_id=?
                 ORDER BY d.doctor_id"""
        args = [dept_id]
    else:
        sql = """SELECT d.*, dp.dept_name, dp.campus_id
                 FROM t_doctor d JOIN t_department dp ON d.dept_id=dp.dept_id
                 WHERE d.status='1' ORDER BY d.dept_id, d.doctor_id"""
        args = []
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.get("/doctors/{doctor_id}")
def get_doctor(doctor_id: str):
    conn = connect()
    try:
        return row_to_dict(conn.execute("SELECT * FROM t_doctor WHERE doctor_id=?", (doctor_id,)).fetchone())
    finally:
        conn.close()
