"""认证路由：注册 / 登录 / 改密 / 找回密码 / 当前用户。

新数据模型：
  t_account(account_no, id_card_no UNIQUE, pwd_hash)  —— 一人一号
  t_patient(patient_id, id_card_no UNIQUE)            —— 自然人
  t_account_patient(account_no, patient_id, relation) —— 多对多绑定
  t_patient_card(patient_id UNIQUE)                   —— 一人一卡
"""
from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from account_service import BindError, bind, default_patient_id, get_or_create_patient
from auth import (
    admin_token, bearer_token, decode_token, hash_password,
    mask_account, patient_token, verify_password,
)
from card_service import ensure_card_for_patient
from database import connect, now_iso, transaction

router = APIRouter(tags=["认证"])


# ---------------------------------------------------------------- 请求体
class LoginIn(BaseModel):
    account_no: str = Field(..., min_length=1, description="患者账号（手机号）")
    password: str = Field(..., min_length=1, description="密码")


class RegisterIn(BaseModel):
    # 长度交由业务层校验，返回可读业务错误码而非 Pydantic 422
    account_no: str = Field(..., min_length=1, max_length=20, description="手机号（账号）")
    password: str = Field(..., min_length=6, max_length=64, description="密码（至少6位）")
    patient_name: str = Field(..., min_length=1, max_length=30, description="真实姓名")
    id_card_no: str = Field(..., min_length=1, max_length=20, description="身份证号")


class AdminLoginIn(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class ChangePasswordIn(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=64)


class ResetPasswordIn(BaseModel):
    account_no: str = Field(..., min_length=1)
    id_card_no: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=64)


# ---------------------------------------------------------------- 鉴权依赖
def _unauthorized(detail: str = "未登录或登录已过期") -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={"code": "UNAUTHORIZED", "message": detail},
        headers={"WWW-Authenticate": "Bearer"},
    )


def current_user(authorization: str | None = Header(None)) -> dict:
    """患者端业务接口鉴权依赖：要求 role=patient。"""
    payload = decode_token(bearer_token(authorization))
    if not payload or payload.get("role") != "patient":
        raise _unauthorized()
    return payload


def current_admin(authorization: str | None = Header(None)) -> dict:
    """管理端业务接口鉴权依赖：要求 role=admin。"""
    payload = decode_token(bearer_token(authorization))
    if not payload or payload.get("role") != "admin":
        raise _unauthorized()
    return payload


# ---------------------------------------------------------------- 注册辅助
def _parse_id_card(id_card_no: str) -> tuple[str, str]:
    """从身份证号解析出生日期与性别；非法格式抛 ValueError。"""
    s = id_card_no.strip().upper()
    if not re.fullmatch(r"\d{15}|\d{17}[\dX]", s):
        raise ValueError("身份证号格式不正确")
    if len(s) == 15:
        birth = "19" + s[6:12]
        birth = f"{birth[0:4]}-{birth[4:6]}-{birth[6:8]}"
        gender = "1" if int(s[-1]) % 2 else "2"
    else:
        birth = f"{s[6:10]}-{s[10:12]}-{s[12:14]}"
        gender = "1" if int(s[16]) % 2 else "2"
        weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
        checks = "10X98765432"
        total = sum(int(s[i]) * weights[i] for i in range(17))
        if checks[total % 11] != s[17]:
            raise ValueError("身份证号校验位不正确")
    try:
        datetime.strptime(birth, "%Y-%m-%d")
    except ValueError:
        raise ValueError("身份证号中的出生日期无效")
    return birth, gender


def _login_response(account_no: str, patient: dict) -> dict:
    return {
        "ok": True,
        "token": patient_token(account_no, patient["patient_id"]),
        "token_type": "Bearer",
        "account_no": account_no,
        "display_account": mask_account(account_no),
        "patient_id": patient["patient_id"],
        "patient_name": patient["patient_name"],
        "id_card_no": patient["id_card_no"],
    }


# ---------------------------------------------------------------- 注册
@router.post("/auth/register")
def patient_register(payload: RegisterIn):
    """注册：身份证一人一号；已有该身份证的就诊人则继承并绑定其就诊卡。"""
    account = payload.account_no.strip()
    id_no = payload.id_card_no.strip().upper()
    name = payload.patient_name.strip()

    if not re.fullmatch(r"1[3-9]\d{9}", account):
        raise HTTPException(400, {"code": "BAD_PHONE", "message": "请输入正确的 11 位手机号"})
    if not name:
        raise HTTPException(400, {"code": "BAD_NAME", "message": "请输入真实姓名"})
    try:
        birth, gender = _parse_id_card(id_no)
    except ValueError as e:
        raise HTTPException(400, {"code": "BAD_ID_CARD", "message": str(e)})

    conn = connect()
    try:
        with transaction(conn):
            if conn.execute(
                "SELECT 1 FROM t_account WHERE account_no=?", (account,)
            ).fetchone():
                raise HTTPException(409, {"code": "ACCOUNT_EXISTS",
                                          "message": "该手机号已注册，请直接登录"})
            if conn.execute(
                "SELECT 1 FROM t_account WHERE id_card_no=?", (id_no,)
            ).fetchone():
                raise HTTPException(409, {
                    "code": "ID_CARD_EXISTS",
                    "message": "该身份证已注册账号，请用原账号登录或找回密码",
                })

            # 按身份证取人（家属代建过则复用同一条自然人记录）
            patient, _created = get_or_create_patient(
                conn, id_card_no=id_no, patient_name=name,
                phone=account, gender=gender, birth_date=birth,
            )
            conn.execute(
                """INSERT INTO t_account
                   (account_no, id_card_no, pwd_hash, account_status, create_time)
                   VALUES (?,?,?,?,?)""",
                (account, id_no, hash_password(payload.password), "1", now_iso()),
            )
            # 本人绑定 + 设为默认
            bind(conn, account_no=account, patient_id=patient["patient_id"],
                 relation="1", is_default=True)
            # 一人一卡：已有卡则复用（绑定），无卡则新建
            ensure_card_for_patient(conn, patient["patient_id"])
        return _login_response(account, patient)
    except BindError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})
    finally:
        conn.close()


# ---------------------------------------------------------------- 登录
@router.post("/auth/login")
def patient_login(payload: LoginIn):
    conn = connect()
    try:
        acct = conn.execute(
            "SELECT * FROM t_account WHERE account_no=?", (payload.account_no.strip(),)
        ).fetchone()
        if not acct or not verify_password(payload.password, acct["pwd_hash"]):
            raise HTTPException(401, {"code": "BAD_CREDENTIALS", "message": "账号或密码错误"})
        if acct["account_status"] != "1":
            raise HTTPException(403, {"code": "ACCOUNT_FROZEN", "message": "账号已被冻结，请联系医院"})

        pid = default_patient_id(conn, acct["account_no"])
        patient = conn.execute(
            "SELECT * FROM t_patient WHERE patient_id=?", (pid,)
        ).fetchone() if pid else None
        if not patient:
            raise HTTPException(500, {"code": "NO_PATIENT", "message": "账号未绑定就诊人，请联系医院"})

        with transaction(conn):
            conn.execute(
                "UPDATE t_account SET last_login=? WHERE account_no=?",
                (now_iso(), acct["account_no"]),
            )
        return _login_response(acct["account_no"], dict(patient))
    finally:
        conn.close()


@router.get("/auth/me")
def patient_me(user: dict = Depends(current_user)):
    conn = connect()
    try:
        acct = conn.execute(
            "SELECT * FROM t_account WHERE account_no=?", (user["account_no"],)
        ).fetchone()
        if not acct:
            raise _unauthorized("账号不存在")
        pid = default_patient_id(conn, acct["account_no"])
        row = conn.execute("SELECT * FROM t_patient WHERE patient_id=?", (pid,)).fetchone()
        if not row:
            raise _unauthorized("账号未绑定就诊人")
        return {
            "ok": True,
            "account_no": acct["account_no"],
            "display_account": mask_account(acct["account_no"]),
            "patient_id": row["patient_id"],
            "patient_name": row["patient_name"],
            "id_card_no": row["id_card_no"],
        }
    finally:
        conn.close()


@router.post("/auth/change-password")
def patient_change_password(payload: ChangePasswordIn, user: dict = Depends(current_user)):
    conn = connect()
    try:
        with transaction(conn):
            acct = conn.execute(
                "SELECT * FROM t_account WHERE account_no=?", (user["account_no"],)
            ).fetchone()
            if not acct or not verify_password(payload.old_password, acct["pwd_hash"]):
                raise HTTPException(400, {"code": "BAD_PASSWORD", "message": "原密码错误"})
            conn.execute(
                "UPDATE t_account SET pwd_hash=? WHERE account_no=?",
                (hash_password(payload.new_password), user["account_no"]),
            )
        return {"ok": True}
    finally:
        conn.close()


@router.post("/auth/logout")
def patient_logout(user: dict = Depends(current_user)):
    """无状态 JWT：服务端不存 session，前端丢弃 token 即退出。"""
    return {"ok": True, "message": "已退出登录"}


@router.post("/auth/reset-password")
def patient_reset_password(payload: ResetPasswordIn):
    """找回密码：手机号 + 身份证号双因子校验（演示用，无需短信验证码）。"""
    conn = connect()
    try:
        account = payload.account_no.strip()
        id_no = payload.id_card_no.strip().upper()
        with transaction(conn):
            acct = conn.execute(
                "SELECT * FROM t_account WHERE account_no=? AND id_card_no=?",
                (account, id_no),
            ).fetchone()
            if not acct:
                raise HTTPException(400, {"code": "VERIFY_FAILED",
                                          "message": "账号与身份证号不匹配"})
            conn.execute(
                "UPDATE t_account SET pwd_hash=? WHERE account_no=?",
                (hash_password(payload.new_password), account),
            )
        return {"ok": True}
    finally:
        conn.close()


# ---------------------------------------------------------------- 管理端（供 admin_app 复用）
def admin_login(payload: AdminLoginIn):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT * FROM t_admin WHERE username=?", (payload.username.strip(),)
        ).fetchone()
        if not row or not verify_password(payload.password, row["pwd_hash"]):
            raise HTTPException(401, {"code": "BAD_CREDENTIALS", "message": "用户名或密码错误"})
        if row["status"] != "1":
            raise HTTPException(403, {"code": "ACCOUNT_DISABLED", "message": "账号已停用"})
        with transaction(conn):
            conn.execute(
                "UPDATE t_admin SET last_login=? WHERE admin_id=?",
                (now_iso(), row["admin_id"]),
            )
        return {
            "ok": True,
            "token": admin_token(row["username"]),
            "token_type": "Bearer",
            "username": row["username"],
            "real_name": row["real_name"],
        }
    finally:
        conn.close()


def admin_me(user: dict = Depends(current_admin)):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT username, real_name, role, status FROM t_admin WHERE username=?",
            (user["sub"],),
        ).fetchone()
        if not row:
            raise _unauthorized("管理员账号不存在")
        return {"ok": True, **dict(row)}
    finally:
        conn.close()
