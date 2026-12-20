"""公共校验规则：注册与新增/编辑就诊人共用同一套口径。

- 手机号：11 位大陆手机号 1[3-9]xxxxxxxxx
- 身份证号：15 位或 18 位（末位可为 X），18 位校验 GB 11643 加权校验位与出生日期
"""
from __future__ import annotations

import re
from datetime import datetime

PHONE_RE = re.compile(r"1[3-9]\d{9}")
ID_CARD_RE = re.compile(r"\d{15}|\d{17}[\dX]")

_ID_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
_ID_CHECKS = "10X98765432"


def is_valid_phone(phone: str) -> bool:
    """11 位大陆手机号。"""
    return bool(PHONE_RE.fullmatch((phone or "").strip()))


def parse_id_card(id_card_no: str) -> tuple[str, str]:
    """从身份证号解析出生日期与性别；非法格式抛 ValueError。"""
    s = (id_card_no or "").strip().upper()
    if not ID_CARD_RE.fullmatch(s):
        raise ValueError("身份证号格式不正确")
    if len(s) == 15:
        birth = "19" + s[6:12]
        birth = f"{birth[0:4]}-{birth[4:6]}-{birth[6:8]}"
        gender = "1" if int(s[-1]) % 2 else "2"
    else:
        birth = f"{s[6:10]}-{s[10:12]}-{s[12:14]}"
        gender = "1" if int(s[16]) % 2 else "2"
        total = sum(int(s[i]) * _ID_WEIGHTS[i] for i in range(17))
        if _ID_CHECKS[total % 11] != s[17]:
            raise ValueError("身份证号校验位不正确")
    try:
        datetime.strptime(birth, "%Y-%m-%d")
    except ValueError:
        raise ValueError("身份证号中的出生日期无效")
    return birth, gender
