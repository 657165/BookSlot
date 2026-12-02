"""消息通知与操作日志查询（按登录账号隔离）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from account_service import own_patient_ids
from database import connect, rows_to_dicts
from models import ReadIn
from routers.auth import current_user
from services import mark_all_read, mark_message_read

router = APIRouter(prefix="", tags=["消息通知"])


@router.get("/notifications")
def list_notifications(
    patient_id: str | None = Query(None),
    unread_only: bool = Query(False),
    user: dict = Depends(current_user),
):
    conn = connect()
    try:
        own = list(own_patient_ids(conn, user["account_no"]))
        if patient_id:
            if patient_id not in own:
                raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权查看该患者消息"})
            sql = "SELECT * FROM t_notification WHERE patient_id=?"
            args: list = [patient_id]
        else:
            if not own:
                return []
            sql = "SELECT * FROM t_notification WHERE patient_id IN ({})".format(
                ",".join("?" * len(own)))
            args = list(own)
        if unread_only:
            sql += " AND read_flag='0'"
        sql += " ORDER BY create_time DESC"
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.post("/notifications/{msg_id}/read")
def read_message(msg_id: str, body: ReadIn, user: dict = Depends(current_user)):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT patient_id FROM t_notification WHERE msg_id=?", (msg_id,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "消息不存在")
        own = own_patient_ids(conn, user["account_no"])
        if row["patient_id"] not in own:
            raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权操作该消息"})
    finally:
        conn.close()
    if not mark_message_read(msg_id, body.read_flag):
        raise HTTPException(404, "消息不存在")
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(patient_id: str = Query(...), user: dict = Depends(current_user)):
    conn = connect()
    try:
        own = own_patient_ids(conn, user["account_no"])
    finally:
        conn.close()
    if patient_id not in own:
        raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权操作该患者消息"})
    return {"ok": True, "updated": mark_all_read(patient_id)}


@router.get("/operation-logs")
def list_logs(
    biz_type: str | None = Query(None),
    biz_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    user: dict = Depends(current_user),
):
    sql = "SELECT * FROM t_operation_log WHERE operator_id=?"
    args: list = [user["account_no"]]
    if biz_type:
        sql += " AND biz_type=?"
        args.append(biz_type)
    if biz_id:
        sql += " AND biz_id=?"
        args.append(biz_id)
    sql += " ORDER BY log_id DESC LIMIT ?"
    args.append(limit)
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()
