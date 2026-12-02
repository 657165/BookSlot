"""后端自检（新数据模型 v2）：建库 → 种子 → 乐观锁预约 → 冲突 → 取消回补 → 一人一卡。"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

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
    for t in ["t_campus", "t_department", "t_doctor", "t_schedule", "t_slot",
              "t_patient", "t_account", "t_account_patient", "t_patient_card",
              "t_appointment", "t_payment"]
}
print("counts:", counts)
assert counts["t_campus"] == 3 and counts["t_department"] == 42
assert counts["t_doctor"] == 42
assert counts["t_patient"] == 6, "2 名演示患者 + 4 名虚拟占号患者"
assert counts["t_account"] == 1, "演示账号 1 个"
assert counts["t_account_patient"] == 2, "绑定 2 条"
assert counts["t_patient_card"] == 6, "一人一卡：6 名自然人各 1 张"
assert counts["t_slot"] == counts["t_schedule"] * 6

# 预占号源必须有预约单与支付流水（三表一致）
occ = conn.execute("SELECT COUNT(*) FROM t_slot WHERE slot_status='1'").fetchone()[0]
occ_no_appt = conn.execute(
    "SELECT COUNT(*) FROM t_slot WHERE slot_status='1' AND appointment_id IS NULL"
).fetchone()[0]
assert occ_no_appt == 0, f"{occ_no_appt} 个已占用号源缺少预约单"
assert counts["t_appointment"] == occ, "预约单数应等于已占用号源数"
assert counts["t_payment"] == occ, "每条种子预约应有 1 条支付流水"
print(f"预占号源 {occ} 个 / 预约 {counts['t_appointment']} 条 / 支付 {counts['t_payment']} 条 —— 三表一致")

# booked_count 必须与该排班真实预约数一致
bad_booked = conn.execute(
    """SELECT COUNT(*) FROM t_schedule s WHERE s.booked_count <>
       (SELECT COUNT(*) FROM t_appointment a
        WHERE a.schedule_id=s.schedule_id AND a.appoint_status='0')"""
).fetchone()[0]
assert bad_booked == 0, f"{bad_booked} 个排班的 booked_count 与预约表不符"
print("booked_count 与预约表: 一致")

# 就诊人不再带 account_no / relation / pwd_hash（已剥离）
cols = {r["name"] for r in conn.execute("PRAGMA table_info(t_patient)").fetchall()}
assert "account_no" not in cols and "relation" not in cols and "pwd_hash" not in cols
print("t_patient 列:", sorted(cols))

# 一人一卡：patient_id 唯一约束存在
card_cols = {r["name"] for r in conn.execute("PRAGMA table_info(t_patient_card)").fetchall()}
assert "patient_id" in card_cols
idx = conn.execute("PRAGMA index_list(t_patient_card)").fetchall()
has_patient_uk = any(
    r["unique"] and any(x["name"] == "patient_id"
                        for x in conn.execute(f"PRAGMA index_info({r['name']})").fetchall())
    for r in idx
)
assert has_patient_uk, "t_patient_card.patient_id 必须有唯一约束"
print("一人一卡唯一约束: OK")

row = conn.execute(
    """SELECT s.schedule_id, s.version, s.remain_count, sl.slot_id
       FROM t_schedule s JOIN t_slot sl ON sl.schedule_id=s.schedule_id
       WHERE s.remain_count>0 AND sl.slot_status='0'
       ORDER BY s.schedule_id, sl.slot_no LIMIT 1"""
).fetchone()
schedule_id, version, remain, slot_id = (
    row["schedule_id"], row["version"], row["remain_count"], row["slot_id"])
conn.close()
print("target:", schedule_id, slot_id, "version", version, "remain", remain)

# 1) 正常预约
a = book_appointment({
    "patient_id": "P20260001", "schedule_id": schedule_id,
    "slot_id": slot_id, "version": version,
})
print("booked:", a["appointment_id"], a["appoint_status"])
assert a["appoint_status"] == "0"

# 2) 重复预约拦截
try:
    book_appointment({"patient_id": "P20260001", "schedule_id": schedule_id,
                      "slot_id": slot_id, "version": version + 1})
    raise AssertionError("duplicate should fail")
except BizError as e:
    print("duplicate blocked:", e.code)
    assert e.code == "DUPLICATE"

# 3) 乐观锁冲突
try:
    book_appointment({"patient_id": "P20260002", "schedule_id": schedule_id,
                      "slot_id": slot_id, "version": version})
    raise AssertionError("stale version should fail")
except BizError as e:
    print("stale version blocked:", e.code)
    assert e.code in ("SLOT_TAKEN", "DUPLICATE")

# 4) 取消回补
cancel_appointment(a["appointment_id"], "行程变更")
conn = connect()
s = conn.execute("SELECT * FROM t_schedule WHERE schedule_id=?", (schedule_id,)).fetchone()
sl = conn.execute("SELECT * FROM t_slot WHERE slot_id=?", (slot_id,)).fetchone()
ap = conn.execute("SELECT * FROM t_appointment WHERE appointment_id=?", (a["appointment_id"],)).fetchone()
cr = conn.execute("SELECT * FROM t_cancel_record WHERE appointment_id=?", (a["appointment_id"],)).fetchone()
noti = conn.execute("SELECT COUNT(*) FROM t_notification WHERE appointment_id=?", (a["appointment_id"],)).fetchone()[0]
logs = conn.execute("SELECT COUNT(*) FROM t_operation_log WHERE biz_id=?", (a["appointment_id"],)).fetchone()[0]
print("after cancel:", {
    "remain": s["remain_count"], "booked": s["booked_count"], "version": s["version"],
    "slot": sl["slot_status"], "appt": ap["appoint_status"],
    "release": cr["release_flag"], "noti": noti, "logs": logs,
})
assert s["remain_count"] == remain and s["booked_count"] == 6 - remain
assert sl["slot_status"] == "0" and sl["appointment_id"] is None
assert ap["appoint_status"] == "1" and cr["release_flag"] == "1"
assert noti == 2 and logs == 2
conn.close()

print("SMOKE TEST PASSED")
