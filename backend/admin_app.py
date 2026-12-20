"""后台管理端 FastAPI 应用（默认端口 4000）。

一站式托管「排班维护」单页 UI + REST API，与患者端 app.py 共用同一个
SQLite（backend/hospital.db）。患者端 8000、管理端 4000 两个进程通过
WAL + BEGIN IMMEDIATE 串行化写操作，互不干扰。

启动：
    uvicorn admin_app:app --reload --port 4000
"""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database import connect, init_db, now_iso, rows_to_dicts, transaction  # noqa: E402
from routers.auth import AdminLoginIn, admin_login, admin_me, current_admin  # noqa: E402
from seed import ensure_admin_account  # noqa: E402
from services import _log  # noqa: E402
from auth import decode_token, token_from_request  # noqa: E402

ADMIN_DIR = BASE_DIR / "admin"

PERIOD_TIMES = {
    "A": ["08:00-08:30", "08:30-09:00", "09:00-09:30",
          "09:30-10:00", "10:00-10:30", "10:30-11:00"],
    "P": ["13:30-14:00", "14:00-14:30", "14:30-15:00",
          "15:00-15:30", "15:30-16:00", "16:00-16:30"],
}
PERIOD_NAME = {"A": "上午", "P": "下午"}


def _pad(n: int, length: int) -> str:
    return str(n).zfill(length)


def _derive_status(remain: int) -> str:
    return "3" if remain <= 0 else "1"


def _schedule_view(row) -> dict:
    d = dict(row)
    d["period_name"] = PERIOD_NAME.get(d.get("visit_period"), d.get("visit_period"))
    d["status_name"] = {"1": "正常", "2": "停诊", "3": "已满"}.get(d.get("schedule_status"), "未知")
    return d


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    ensure_admin_account()
    yield


app = FastAPI(
    title="浙大一院预约挂号系统 · 后台管理 API",
    version="1.0.0",
    description="排班维护：批量生成 / 编辑 / 停诊复诊 / 删除，与患者端共用 SQLite。",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


# 统一鉴权中间件：/admin 页面与其登录接口放行；其余 /admin/* API 要求 admin Token。
@app.middleware("http")
async def admin_auth_middleware(request, call_next):
    path = request.url.path
    open_paths = ("/admin", "/admin/", "/admin/auth/login", "/admin/auth/me",
                  "/", "/docs", "/openapi.json")
    if path.startswith("/admin") and path not in open_paths:
        payload = decode_token(token_from_request(request.headers, request.query_params))
        if not payload or payload.get("role") != "admin":
            return JSONResponse(
                status_code=401,
                content={"detail": {"code": "UNAUTHORIZED", "message": "未登录或登录已过期"}},
                headers={"WWW-Authenticate": "Bearer"},
            )
    return await call_next(request)


# ---------------------------------------------------------------- 请求体
class BatchScheduleIn(BaseModel):
    doctor_id: str
    date_from: str
    date_to: str
    periods: list[str] = Field(default_factory=lambda: ["A", "P"])
    total_count: int = Field(6, ge=1, le=24)
    reg_fee: float | None = None
    room_no: str = ""


class ScheduleUpdateIn(BaseModel):
    room_no: str | None = None
    reg_fee: float | None = Field(None, ge=0)


class StatusIn(BaseModel):
    status: str  # 1=复诊 2=停诊


# ---------------------------------------------------------------- 页面
@app.get("/admin", include_in_schema=False)
@app.get("/admin/", include_in_schema=False)
def admin_page():
    return FileResponse(str(ADMIN_DIR / "index.html"))


@app.get("/")
def root():
    return {
        "name": "浙大一院预约挂号系统 · 后台管理",
        "ui": "/admin",
        "docs": "/docs",
        "auth": "/admin/auth/login",
        "api": ["/admin/catalog", "/admin/schedules", "/admin/schedules/batch",
                "/admin/schedules/{id}", "/admin/schedules/{id}/status", "/admin/stats"],
    }


# ---------------------------------------------------------------- 管理员认证（放行）
@app.post("/admin/auth/login")
def login(payload: AdminLoginIn):
    return admin_login(payload)


@app.get("/admin/auth/me")
def me(user: dict = Depends(current_admin)):
    return admin_me(user)


# ---------------------------------------------------------------- 元数据
@app.get("/admin/catalog")
def catalog():
    conn = connect()
    try:
        return {
            "campuses": rows_to_dicts(conn.execute(
                "SELECT campus_id, campus_name FROM t_campus ORDER BY sort_no").fetchall()),
            "departments": rows_to_dicts(conn.execute(
                "SELECT dept_id, dept_name, campus_id FROM t_department ORDER BY campus_id, sort_no").fetchall()),
            "doctors": rows_to_dicts(conn.execute(
                """SELECT d.doctor_id, d.doctor_name, d.title, d.dept_id, dp.campus_id, d.fee
                   FROM t_doctor d JOIN t_department dp ON d.dept_id=dp.dept_id
                   WHERE d.status='1' ORDER BY dp.campus_id, d.dept_id, d.doctor_id""").fetchall()),
        }
    finally:
        conn.close()


@app.get("/admin/stats")
def stats():
    conn = connect()
    try:
        def one(sql, args=()):
            return conn.execute(sql, args).fetchone()[0]
        return {
            "schedules": one("SELECT COUNT(*) FROM t_schedule"),
            "slots": one("SELECT COUNT(*) FROM t_slot"),
            "available_slots": one("SELECT COUNT(*) FROM t_slot WHERE slot_status='0'"),
            "stopped": one("SELECT COUNT(*) FROM t_schedule WHERE schedule_status='2'"),
            "appointments": one("SELECT COUNT(*) FROM t_appointment WHERE appoint_status='0'"),
        }
    finally:
        conn.close()


# ---------------------------------------------------------------- 排班查询
@app.get("/admin/schedules")
def list_schedules(
    campus_id: str | None = Query(None),
    dept_id: str | None = Query(None),
    doctor_id: str | None = Query(None),
    schedule_status: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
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
        ("s.doctor_id", doctor_id), ("s.schedule_status", schedule_status),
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
    sql += " ORDER BY s.visit_date, s.visit_period, s.doctor_id LIMIT ?"
    args.append(limit)
    conn = connect()
    try:
        return [_schedule_view(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


@app.get("/admin/schedules/{schedule_id}/slots")
def schedule_slots(schedule_id: str):
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(
            "SELECT * FROM t_slot WHERE schedule_id=? ORDER BY slot_no", (schedule_id,)
        ).fetchall())
    finally:
        conn.close()


# ---------------------------------------------------------------- 批量生成
@app.post("/admin/schedules/batch", status_code=201)
def batch_generate(payload: BatchScheduleIn):
    conn = connect()
    try:
        doctor = conn.execute(
            "SELECT * FROM t_doctor WHERE doctor_id=?", (payload.doctor_id,)
        ).fetchone()
        if not doctor:
            raise HTTPException(404, "医生不存在")
        d_from = date.fromisoformat(payload.date_from)
        d_to = date.fromisoformat(payload.date_to)
        if d_from > d_to:
            raise HTTPException(400, "开始日期不能晚于结束日期")
        if (d_to - d_from).days > 60:
            raise HTTPException(400, "单次最多生成 60 天")
        periods = [p for p in payload.periods if p in PERIOD_TIMES]
        if not periods:
            raise HTTPException(400, "至少选择一个时段")
        fee = payload.reg_fee if payload.reg_fee is not None else doctor["fee"]
        total = payload.total_count
        ts = now_iso()
        created = skipped = slot_count = 0

        with transaction(conn):
            cur = d_from
            while cur <= d_to:
                for period_code in periods:
                    times = PERIOD_TIMES[period_code]
                    schedule_id = f"PB{cur.strftime('%Y%m%d')}{payload.doctor_id}{period_code}"
                    if conn.execute(
                        "SELECT 1 FROM t_schedule WHERE schedule_id=?", (schedule_id,)
                    ).fetchone():
                        skipped += 1
                        continue
                    conn.execute(
                        """INSERT INTO t_schedule
                           (schedule_id, doctor_id, dept_id, campus_id, visit_date, visit_period,
                            visit_type, room_no, total_count, booked_count, remain_count, reg_fee,
                            schedule_status, version, create_time, update_time)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (schedule_id, doctor["doctor_id"], doctor["dept_id"],
                         conn.execute("SELECT campus_id FROM t_department WHERE dept_id=?",
                                      (doctor["dept_id"],)).fetchone()[0],
                         cur.isoformat(), period_code, "1", payload.room_no,
                         total, 0, total, fee, "1", 1, ts, ts),
                    )
                    for slot_no in range(1, total + 1):
                        conn.execute(
                            """INSERT INTO t_slot
                               (slot_id, schedule_id, slot_no, slot_time, slot_status,
                                appointment_id, lock_time, create_time, update_time)
                               VALUES (?,?,?,?,?,?,?,?,?)""",
                            (f"{schedule_id}{_pad(slot_no, 2)}", schedule_id, slot_no,
                             times[(slot_no - 1) % len(times)], "0", None, None, ts, ts),
                        )
                        slot_count += 1
                    created += 1
                cur += timedelta(days=1)

        _log(conn, "05", payload.doctor_id, "批量生成排班", None, None,
             f"{d_from}~{d_to} 生成 {created} 条排班 / {slot_count} 个号源，跳过 {skipped}",
             operator_id="admin")
        return {"ok": True, "created": created, "slots": slot_count, "skipped": skipped}
    finally:
        conn.close()


# ---------------------------------------------------------------- 编辑
@app.put("/admin/schedules/{schedule_id}")
def update_schedule(schedule_id: str, payload: ScheduleUpdateIn):
    conn = connect()
    try:
        with transaction(conn):
            row = conn.execute(
                "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "排班不存在")
            sets, args = [], []
            if payload.room_no is not None:
                sets.append("room_no=?")
                args.append(payload.room_no)
            if payload.reg_fee is not None:
                sets.append("reg_fee=?")
                args.append(payload.reg_fee)
            if not sets:
                raise HTTPException(400, "没有可更新的字段")
            sets += ["version=version+1", "update_time=?"]
            args += [now_iso(), schedule_id]
            conn.execute(f"UPDATE t_schedule SET {','.join(sets)} WHERE schedule_id=?", args)
            _log(conn, "05", schedule_id, "编辑排班", None, None, "管理端修改诊室/挂号费", operator_id="admin")
        return _schedule_view(conn.execute(
            "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
        ).fetchone())
    finally:
        conn.close()


# ---------------------------------------------------------------- 停诊 / 复诊
@app.patch("/admin/schedules/{schedule_id}/status")
def set_status(schedule_id: str, payload: StatusIn):
    if payload.status not in ("1", "2"):
        raise HTTPException(400, "status 只能是 1（复诊）或 2（停诊）")
    conn = connect()
    try:
        with transaction(conn):
            row = conn.execute(
                "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "排班不存在")
            before = row["schedule_status"]
            ts = now_iso()
            if payload.status == "2":  # 停诊：可约号源置为停用，已预约不动
                conn.execute(
                    "UPDATE t_slot SET slot_status='2', update_time=? "
                    "WHERE schedule_id=? AND slot_status='0'", (ts, schedule_id)
                )
                conn.execute(
                    "UPDATE t_schedule SET schedule_status='2', version=version+1, update_time=? "
                    "WHERE schedule_id=?", (ts, schedule_id)
                )
            else:  # 复诊：停用号源恢复可约
                conn.execute(
                    "UPDATE t_slot SET slot_status='0', update_time=? "
                    "WHERE schedule_id=? AND slot_status='2'", (ts, schedule_id)
                )
                remain = conn.execute(
                    "SELECT COUNT(*) FROM t_slot WHERE schedule_id=? AND slot_status='0'",
                    (schedule_id,),
                ).fetchone()[0]
                conn.execute(
                    "UPDATE t_schedule SET schedule_status=?, remain_count=?, version=version+1, update_time=? "
                    "WHERE schedule_id=?", (_derive_status(remain), remain, ts, schedule_id)
                )
            _log(conn, "05", schedule_id, "停诊" if payload.status == "2" else "复诊",
                 before, payload.status, "管理端切换排班状态", operator_id="admin")
        return _schedule_view(conn.execute(
            "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
        ).fetchone())
    finally:
        conn.close()


# ---------------------------------------------------------------- 删除
@app.delete("/admin/schedules/{schedule_id}")
def delete_schedule(schedule_id: str):
    conn = connect()
    try:
        with transaction(conn):
            row = conn.execute(
                "SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "排班不存在")
            booked = conn.execute(
                "SELECT COUNT(*) FROM t_appointment WHERE schedule_id=? AND appoint_status='0'",
                (schedule_id,),
            ).fetchone()[0]
            if booked:
                raise HTTPException(409, f"该排班已有 {booked} 条有效预约，不能删除")
            slot_count = conn.execute(
                "SELECT COUNT(*) FROM t_slot WHERE schedule_id=?", (schedule_id,)
            ).fetchone()[0]
            conn.execute("DELETE FROM t_slot WHERE schedule_id=?", (schedule_id,))
            conn.execute("DELETE FROM t_schedule WHERE schedule_id=?", (schedule_id,))
            _log(conn, "05", schedule_id, "删除排班", row["schedule_status"], None,
                 f"删除 {slot_count} 个号源", operator_id="admin")
        return {"ok": True, "slots_deleted": slot_count}
    finally:
        conn.close()
