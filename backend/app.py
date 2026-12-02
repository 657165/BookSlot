"""浙大一院预约挂号系统后端入口（FastAPI + SQLite）。

启动：
    uvicorn app:app --reload --port 8000
访问：
    http://127.0.0.1:8000/docs   Swagger 接口文档
"""
from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio
import contextlib

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import connect, init_db
from seed import seed_database

# 未支付预约的兜底清理间隔（秒）与超时时长（分钟）
EXPIRE_INTERVAL_SECONDS = 60
PAY_TIMEOUT_MINUTES = 15


async def _expire_loop():
    """定期兜底：每 60 秒把超时未支付的预约作废并释放号源。

    惰性校验（/slots 与抢号时）保证用户视角永远准确；
    这个循环只负责把没人访问的过期单物理清理掉，允许几十秒延迟。
    """
    from services import expire_unpaid_appointments
    while True:
        try:
            n = expire_unpaid_appointments(PAY_TIMEOUT_MINUTES)
            if n:
                print(f"[expire] 已释放 {n} 个超时未支付预约的号源")
        except Exception as e:  # 单次失败不能终止循环
            print(f"[expire] 清理失败: {e}")
        await asyncio.sleep(EXPIRE_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    conn = connect()
    empty = conn.execute("SELECT COUNT(*) FROM t_campus").fetchone()[0] == 0
    conn.close()
    if empty:
        seed_database()
    else:
        # 兼容已有库：确保演示管理员账号存在（幂等）
        from seed import ensure_admin_account
        ensure_admin_account()

    # 启动兜底清理任务
    task = asyncio.create_task(_expire_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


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

from routers import appointments, auth, bootstrap, catalog, messages, patients, schedules  # noqa: E402

# 认证相关接口放行；业务接口统一挂 current_user 依赖做 Bearer Token 鉴权。
app.include_router(auth.router)
app.include_router(bootstrap.router, dependencies=[Depends(auth.current_user)])
app.include_router(catalog.router, dependencies=[Depends(auth.current_user)])
app.include_router(schedules.router, dependencies=[Depends(auth.current_user)])
app.include_router(appointments.router, dependencies=[Depends(auth.current_user)])
app.include_router(patients.router, dependencies=[Depends(auth.current_user)])
app.include_router(messages.router, dependencies=[Depends(auth.current_user)])


@app.get("/")
def root():
    return {
        "name": "浙大一院预约挂号系统 API",
        "docs": "/docs",
        "endpoints": [
            "/auth/register", "/auth/login", "/auth/me", "/auth/logout",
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
