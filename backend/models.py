"""请求体 Pydantic 模型（字段与 docx 第 3 章对齐）。"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class BookIn(BaseModel):
    patient_id: str
    schedule_id: str
    slot_id: str
    version: int = Field(ge=0)
    channel: str = "1"


class CancelIn(BaseModel):
    reason: str = ""


class PatientIn(BaseModel):
    patient_name: str
    id_card_no: str
    phone: str
    gender: str = "1"
    birth_date: str = ""
    relation: str = "2"
    account_no: str = "18800006362"


class PatientUpdate(BaseModel):
    patient_name: Optional[str] = None
    id_card_no: Optional[str] = None
    phone: Optional[str] = None
    gender: Optional[str] = None
    birth_date: Optional[str] = None
    relation: Optional[str] = None


class ReadIn(BaseModel):
    read_flag: str = "1"
