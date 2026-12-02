"""消息通知与操作日志查询。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from database import connect, rows_to_dicts
from models import ReadIn
from services import mark_all_read, mark_message_read

router = APIRouter(prefix="", tags=["消息通知"])


@router.get("/notifications")
def list_notifications(
    patient_id: str | None = Query(None),
    unread_only: bool = Query(False),
):
    sql = "SELECT * FROM t_notification WHERE 1=1"
    args: list = []
    if patient_id:
        sql += " AND patient_id=?"
        args.append(patient_id)
    if unread_only:
        sql += " AND read_flag='0'"
    sql += " ORDER BY create_time DESC"
    conn = connect()
    try:
        return rows_to_dicts(conn.execute(sql, args).fetchall())
    finally:
        conn.close()


@router.post("/notifications/{msg_id}/read")
def read_message(msg_id: str, body: ReadIn):
    if not mark_message_read(msg_id, body.read_flag):
        raise HTTPException(404, "消息不存在")
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(patient_id: str = Query(...)):
    return {"ok": True, "updated": mark_all_read(patient_id)}


@router.get("/operation-logs")
def list_logs(
    biz_type: str | None = Query(None),
    biz_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    sql = "SELECT * FROM t_operation_log WHERE 1=1"
    args: list = []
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
