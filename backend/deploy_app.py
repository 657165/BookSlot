"""单端口部署入口（云沙箱 / 容器 / 单机演示均可）。

背景：原项目本地开发是三进程（患者端 API:8000、管理端 API:4000、Vite H5:5000）。
云端沙箱只暴露 **一个** 端口（环境变量 PORT），因此这里把三端合并成一个
FastAPI 进程：

    /            → 患者端 H5 静态产物（dist/build/h5 或 backend/static_h5）
    /api/**      → 患者端 API（原 app.py，Vite 代理原样搬进进程内）
    /admin/**    → 后台管理端页面与 API（原 admin_app.py）
    /api/docs    → Swagger 接口文档

本地调试（不动现有三端）：
    uvicorn deploy_app:app --port 8100
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import admin_app as admin_mod  # noqa: E402
import app as patient_mod  # noqa: E402
from auth import decode_token, token_from_request  # noqa: E402
from database import connect, init_db  # noqa: E402
from seed import ensure_admin_account, seed_database  # noqa: E402


def _find_h5_dir() -> Path | None:
    """H5 静态目录：显式环境变量 > backend/static_h5 > 仓库根 dist/build/h5。"""
    candidates = [
        Path(os.environ["BOOKSLOT_H5_DIR"]) if os.environ.get("BOOKSLOT_H5_DIR") else None,
        BASE_DIR / "static_h5",
        BASE_DIR.parent / "dist" / "build" / "h5",
    ]
    for d in candidates:
        if d and (d / "index.html").is_file():
            return d
    return None


H5_DIR = _find_h5_dir()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    conn = connect()
    empty = conn.execute("SELECT COUNT(*) FROM t_campus").fetchone()[0] == 0
    live = conn.execute(
        "SELECT COUNT(*) FROM t_schedule WHERE visit_date >= date('now','localtime')"
    ).fetchone()[0]
    conn.close()

    if empty or live == 0:
        # 空库或排班全部过期（种子只排未来 14 天）：自动重建，保证线上演示可用
        if not empty:
            init_db(force=True)
        seed_database()
    else:
        ensure_admin_account()

    task = asyncio.create_task(patient_mod._expire_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


# 主应用自身不挂 /docs（患者端 app 挂载在 /api 下后，文档在 /api/docs）
main = FastAPI(
    title="浙大一院预约挂号系统 · 部署入口",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# 患者端 API：原 app 整体挂到 /api，对应前端 BASE_URL='/api'
main.mount("/api", patient_mod.app)

# 管理端：把 admin_app 的 /admin/** 路由挂到主应用（其 / 根路由与文档不迁入）
for _route in admin_mod.app.routes:
    if isinstance(_route, APIRoute) and _route.path.startswith("/admin"):
        main.router.routes.append(_route)


# 管理端鉴权中间件（与 admin_app.py 口径一致）
@main.middleware("http")
async def admin_auth_middleware(request: Request, call_next):
    path = request.url.path
    open_paths = ("/admin", "/admin/", "/admin/auth/login", "/admin/auth/me")
    if path.startswith("/admin") and path not in open_paths:
        payload = decode_token(token_from_request(request.headers, request.query_params))
        if not payload or payload.get("role") != "admin":
            return JSONResponse(
                status_code=401,
                content={"detail": {"code": "UNAUTHORIZED", "message": "未登录或登录已过期"}},
                headers={"WWW-Authenticate": "Bearer"},
            )
    return await call_next(request)


if H5_DIR is not None:
    _assets = H5_DIR / "assets"
    if _assets.is_dir():
        main.mount("/assets", StaticFiles(directory=str(_assets)), name="h5-assets")

    @main.get("/", include_in_schema=False)
    def h5_index():
        return FileResponse(str(H5_DIR / "index.html"))

    @main.get("/{asset_path:path}", include_in_schema=False)
    def h5_asset(asset_path: str):
        # 仅返回 H5 目录内真实存在的文件，其余 404（避免吞掉未知接口）
        target = (H5_DIR / asset_path).resolve()
        try:
            target.relative_to(H5_DIR.resolve())
        except ValueError:
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        if target.is_file():
            return FileResponse(str(target))
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
else:
    @main.get("/", include_in_schema=False)
    def root_info():
        return {
            "name": "浙大一院预约挂号系统",
            "api_docs": "/api/docs",
            "admin": "/admin",
            "hint": "未找到 H5 构建产物（dist/build/h5 或 backend/static_h5），仅 API 可用",
        }


# uvicorn deploy_app:app 的约定入口
app = main

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8100")))
