"""请求体 Pydantic 模型（字段与 docx 第 3 章对齐）。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class BookIn(BaseModel):
    patient_id: str
    schedule_id: str
    slot_id: str
    # 号源级乐观锁（推荐）：抢号时校验该号源的版本
    slot_version: int | None = Field(None, ge=0)
    # 排班级版本：仅兼容旧客户端，不再参与并发校验
    version: int | None = Field(None, ge=0)
    channel: str = "1"


class CancelIn(BaseModel):
    reason: str = ""


class ReadIn(BaseModel):
    read_flag: str = "1"


class LoginIn(BaseModel):
    """患者登录（与 routers/auth.py 保持一致，便于 Swagger 展示）。"""
    account_no: str
    password: str


# 说明：v2 数据模型下，就诊人的创建/更新模型定义在 routers/patients.py
# （PatientCreateIn / PatientUpdateIn），因为 relation 属于账号绑定关系而非自然人属性，
# 旧的 PatientIn / PatientUpdate 已移除，避免误用导致写入不存在的列。
