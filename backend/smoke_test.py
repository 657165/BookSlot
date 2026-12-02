"""后端自检：建库 → 种子 → 乐观锁预约 → 冲突 → 取消回补。"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# 使用临时数据库，避免污染开发库
tmp = Path(tempfile.gettempdir()) / "zju1-smoke.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(tmp) + suffix)
    if p.exists():
        p.unlink()
os.environ["ZJU1_DB_PATH"] = str(tmp)

import database  # noqa: E402

database.DB_PATH = tmp
from database import connect, init_db  # noqa: E402
from seed import seed_database  # noqa: E402
from services import BizError, book_appointment, cancel_appointment  # noqa: E402

init_db(force=True)
stats = seed_database(reset=True)
print("seed:", stats)

conn = connect()
counts = {
    t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    for t in ["t_campus", "t_department", "t_doctor", "t_schedule", "t_slot", "t_patient"]
}
print("counts:", counts)
assert counts["t_campus"] == 3 and counts["t_department"] == 42
assert counts["t_doctor"] == 42 and counts["t_patient"] == 2
assert counts["t_schedule"] > 0 and counts["t_slot"] == counts["t_schedule"] * 6

# 找一条还有号源的排班和可约号源
row = conn.execute(
    """SELECT s.schedule_id, s.version, s.remain_count, sl.slot_id
       FROM t_schedule s JOIN t_slot sl ON sl.schedule_id=s.schedule_id
       WHERE s.remain_count>0 AND sl.slot_status='0'
       ORDER BY s.schedule_id, sl.slot_no LIMIT 1"""
).fetchone()
schedule_id, version, remain, slot_id = row["schedule_id"], row["version"], row["remain_count"], row["slot_id"]
conn.close()
print("target:", schedule_id, slot_id, "version", version, "remain", remain)

# 1) 正常预约
a = book_appointment({
    "patient_id": "P20260001",
    "schedule_id": schedule_id,
    "slot_id": slot_id,
    "version": version,
})
print("booked:", a["appointment_id"], a["appoint_status"], a["pay_status"])
assert a["appoint_status"] == "0"

# 2) 重复预约拦截
try:
    book_appointment({
        "patient_id": "P20260001", "schedule_id": schedule_id,
        "slot_id": slot_id, "version": version + 1,
    })
    raise AssertionError("duplicate should fail")
except BizError as e:
    print("duplicate blocked:", e.code, e.message)
    assert e.code == "DUPLICATE"

# 3) 乐观锁冲突（换患者、旧版本号）
try:
    book_appointment({
        "patient_id": "P20260002", "schedule_id": schedule_id,
        "slot_id": slot_id, "version": version,
    })
    raise AssertionError("stale version should fail")
except BizError as e:
    print("stale version blocked:", e.code, e.message)
    assert e.code in ("SLOT_TAKEN", "DUPLICATE")

# 4) 取消回补（日期在未来，未超时）
r = cancel_appointment(a["appointment_id"], "行程变更")
print("cancel:", r)
conn = connect()
s = conn.execute("SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)).fetchone()
sl = conn.execute("SELECT * FROM t_slot WHERE slot_id=?", (slot_id,)).fetchone()
ap = conn.execute("SELECT * FROM t_appointment WHERE appointment_id=?", (a["appointment_id"],)).fetchone()
cr = conn.execute("SELECT * FROM t_cancel_record WHERE appointment_id=?", (a["appointment_id"],)).fetchone()
noti = conn.execute("SELECT COUNT(*) FROM t_notification WHERE appointment_id=?", (a["appointment_id"],)).fetchone()[0]
logs = conn.execute("SELECT COUNT(*) FROM t_operation_log WHERE biz_id=?", (a["appointment_id"],)).fetchone()[0]
print("after cancel:", {
    "remain": s["remain_count"], "booked": s["booked_count"], "version": s["version"],
    "slot_status": sl["slot_status"], "slot_appointment": sl["appointment_id"],
    "appoint_status": ap["appoint_status"], "release_flag": cr["release_flag"],
    "notifications": noti, "logs": logs,
})
assert s["remain_count"] == remain and s["booked_count"] == 6 - remain
assert sl["slot_status"] == "0" and sl["appointment_id"] is None
assert ap["appoint_status"] == "1" and cr["release_flag"] == "1"
assert noti == 2 and logs == 2
conn.close()

print("SMOKE TEST PASSED")
