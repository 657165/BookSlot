"""就诊人管理端点（按账号绑定关系隔离）。

数据模型变更后：
- t_patient 只存自然人，不再有 account_no / relation
- 归属关系走 t_account_patient（account_no, patient_id, relation）
- 就诊卡一人一张，由 card_service 统一发卡
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from account_service import BindError, bind, get_or_create_patient, own_patient_ids
from card_service import ensure_card_for_patient
from database import connect, now_iso, rows_to_dicts, transaction
from routers.auth import current_user
from validators import is_valid_phone, parse_id_card

router = APIRouter(prefix="", tags=["患者服务"])


class PatientCreateIn(BaseModel):
    patient_name: str
    id_card_no: str
    phone: str
    gender: str = "1"
    birth_date: str = ""
    relation: str = "2"


class PatientUpdateIn(BaseModel):
    patient_name: str | None = None
    phone: str | None = None
    gender: str | None = None
    birth_date: str | None = None
    relation: str | None = None


def _own_view(conn, account_no: str) -> list[dict]:
    """返回该账号绑定的就诊人，附带 relation / is_default / 就诊卡。"""
    rows = conn.execute(
        """SELECT p.*, ap.relation, ap.is_default
           FROM t_account_patient ap
           JOIN t_patient p ON p.patient_id = ap.patient_id
           WHERE ap.account_no=?
           ORDER BY ap.is_default DESC, ap.relation ASC, ap.bind_time ASC""",
        (account_no,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        card = conn.execute(
            "SELECT * FROM t_patient_card WHERE patient_id=?", (d["patient_id"],)
        ).fetchone()
        d["card"] = dict(card) if card else None
        out.append(d)
    return out


def _assert_bound(conn, patient_id: str, account_no: str) -> dict:
    row = conn.execute(
        """SELECT p.*, ap.relation, ap.is_default
           FROM t_account_patient ap
           JOIN t_patient p ON p.patient_id = ap.patient_id
           WHERE ap.account_no=? AND ap.patient_id=?""",
        (account_no, patient_id),
    ).fetchone()
    if not row:
        # 区分「不存在」与「无权访问」
        exists = conn.execute(
            "SELECT 1 FROM t_patient WHERE patient_id=?", (patient_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(404, "就诊人不存在")
        raise HTTPException(403, {"code": "FORBIDDEN", "message": "无权访问该就诊人"})
    return dict(row)


@router.get("/patients")
def list_patients(user: dict = Depends(current_user)):
    conn = connect()
    try:
        return _own_view(conn, user["account_no"])
    finally:
        conn.close()


@router.get("/patients/{patient_id}")
def get_patient(patient_id: str, user: dict = Depends(current_user)):
    conn = connect()
    try:
        row = _assert_bound(conn, patient_id, user["account_no"])
        cards = rows_to_dicts(conn.execute(
            "SELECT * FROM t_patient_card WHERE patient_id=?", (patient_id,)
        ).fetchall())
        row["cards"] = cards
        return row
    finally:
        conn.close()


@router.post("/patients", status_code=201)
def create_patient(body: PatientCreateIn, user: dict = Depends(current_user)):
    """新增就诊人：按身份证复用自然人；无卡则发卡；绑定到当前账号。

    校验口径与注册（/auth/register）一致：姓名非空、手机号 11 位、
    身份证 15/18 位 + 校验位 + 出生日期，性别与出生日期由身份证推导。
    """
    account = user["account_no"]
    name = body.patient_name.strip()
    phone = body.phone.strip()
    id_no = body.id_card_no.strip().upper()
    if not name:
        raise HTTPException(400, {"code": "BAD_NAME", "message": "请输入姓名"})
    if not is_valid_phone(phone):
        raise HTTPException(400, {"code": "BAD_PHONE", "message": "请输入正确的 11 位手机号"})
    try:
        birth, gender = parse_id_card(id_no)
    except ValueError as e:
        raise HTTPException(400, {"code": "BAD_ID_CARD", "message": str(e)})
    if body.relation not in ("1", "2", "3"):
        body.relation = "2"

    conn = connect()
    try:
        with transaction(conn):
            owned = own_patient_ids(conn, account)
            exist_patient = conn.execute(
                "SELECT * FROM t_patient WHERE id_card_no=?", (id_no,)
            ).fetchone()
            if exist_patient and exist_patient["patient_id"] in owned:
                raise HTTPException(409, {
                    "code": "ALREADY_BOUND", "message": "该就诊人已在您的账号下",
                })

            patient, _created = get_or_create_patient(
                conn, id_card_no=id_no, patient_name=name,
                phone=phone, gender=gender, birth_date=birth,
            )
            bind(conn, account_no=account, patient_id=patient["patient_id"],
                 relation=body.relation,
                 is_default=(body.relation == "1"))
            ensure_card_for_patient(conn, patient["patient_id"])
            return {
                "patient_id": patient["patient_id"],
                "card": dict(conn.execute(
                    "SELECT * FROM t_patient_card WHERE patient_id=?",
                    (patient["patient_id"],),
                ).fetchone()),
            }
    except BindError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})
    finally:
        conn.close()


@router.put("/patients/{patient_id}")
def edit_patient(patient_id: str, body: PatientUpdateIn, user: dict = Depends(current_user)):
    conn = connect()
    try:
        existing = _assert_bound(conn, patient_id, user["account_no"])
        data = body.model_dump(exclude_none=True)
        if not data:
            raise HTTPException(400, {"code": "PARAM", "message": "没有可更新的字段"})
        relation = data.pop("relation", None)
        if relation is not None and relation not in ("1", "2", "3"):
            raise HTTPException(400, {"code": "PARAM", "message": "relation 取值非法"})
        if "patient_name" in data:
            data["patient_name"] = data["patient_name"].strip()
            if not data["patient_name"]:
                raise HTTPException(400, {"code": "BAD_NAME", "message": "请输入姓名"})
        if "phone" in data:
            data["phone"] = data["phone"].strip()
            if not is_valid_phone(data["phone"]):
                raise HTTPException(400, {"code": "BAD_PHONE", "message": "请输入正确的 11 位手机号"})
        if "birth_date" in data and data["birth_date"]:
            try:
                datetime.strptime(data["birth_date"], "%Y-%m-%d")
            except ValueError:
                raise HTTPException(400, {"code": "PARAM", "message": "出生日期格式应为 YYYY-MM-DD"})
        # 性别 / 出生日期始终以身份证推导为准，忽略手填值（与注册一致）
        try:
            birth, gender = parse_id_card(existing["id_card_no"])
            data["gender"] = gender
            data["birth_date"] = birth
        except ValueError:
            pass
        with transaction(conn):
            if data:
                sets = ",".join(f"{k}=?" for k in data)
                conn.execute(f"UPDATE t_patient SET {sets} WHERE patient_id=?",
                             list(data.values()) + [patient_id])
            if relation:
                bind(conn, account_no=user["account_no"], patient_id=patient_id,
                     relation=relation, is_default=(relation == "1"))
        conn2 = connect()
        try:
            return _assert_bound(conn2, patient_id, user["account_no"])
        finally:
            conn2.close()
    except BindError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})
    finally:
        conn.close()


@router.post("/patients/{patient_id}/default")
def set_default_patient(patient_id: str, user: dict = Depends(current_user)):
    conn = connect()
    try:
        _assert_bound(conn, patient_id, user["account_no"])
        with transaction(conn):
            conn.execute(
                "UPDATE t_account_patient SET is_default=CASE WHEN patient_id=? THEN '1' ELSE '0' END "
                "WHERE account_no=?",
                (patient_id, user["account_no"]),
            )
        return {"ok": True}
    finally:
        conn.close()


@router.get("/patient-cards")
def list_cards(patient_id: str | None = Query(None), user: dict = Depends(current_user)):
    conn = connect()
    try:
        if patient_id:
            _assert_bound(conn, patient_id, user["account_no"])
            return rows_to_dicts(conn.execute(
                "SELECT * FROM t_patient_card WHERE patient_id=?", (patient_id,)
            ).fetchall())
        own = own_patient_ids(conn, user["account_no"])
        if not own:
            return []
        return rows_to_dicts(conn.execute(
            "SELECT * FROM t_patient_card WHERE patient_id IN ({})".format(
                ",".join("?" * len(own))),
            list(own),
        ).fetchall())
    finally:
        conn.close()
