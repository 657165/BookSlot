"""浙大一院预约挂号系统后端入口（FastAPI + SQLite）。

启动：
    uvicorn app:app --reload --port 8000
访问：
    http://127.0.0.1:8000/docs   Swagger 接口文档
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import connect, init_db
from seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    conn = connect()
    empty = conn.execute("SELECT COUNT(*) FROM t_campus").fetchone()[0] == 0
    conn.close()
    if empty:
        seed_database()
    yield


app = FastAPI(
    title="浙大一院预约挂号系统 API",
    version="1.0.0",
    description="依据层次结构图与数据库表结构设计实现：号源查询 / 预约挂号 / 取消预约",
    lifespan=lifespan,
)

# uni-app H5 本地预览跨域；生产环境可收窄 allow_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from routers import appointments, bootstrap, catalog, messages, patients, schedules  # noqa: E402

app.include_router(bootstrap.router)
app.include_router(catalog.router)
app.include_router(schedules.router)
app.include_router(appointments.router)
app.include_router(patients.router)
app.include_router(messages.router)


@app.get("/")
def root():
    return {
        "name": "浙大一院预约挂号系统 API",
        "docs": "/docs",
        "endpoints": [
            "/bootstrap", "/campuses", "/departments", "/doctors",
            "/schedules", "/slots",
            "/appointments", "/patients", "/notifications",
        ],
    }


@app.get("/health")
def health():
    conn = connect()
    try:
        counts = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in [
                "t_campus", "t_department", "t_doctor", "t_schedule", "t_slot",
                "t_patient", "t_appointment", "t_notification", "t_operation_log",
            ]
        }
        return {"ok": True, "counts": counts}
    finally:
        conn.close()


@app.post("/reset-demo")
def reset_demo():
    """对应前端「我的 → 重置演示数据」：重建表并重新写入种子。"""
    init_db(force=True)
    return {"ok": True, "seed": seed_database(reset=False)}
