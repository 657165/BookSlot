"""验证超时未支付自动释放：惰性校验 + 定期兜底。

通过直接改写 appoint_time 模拟"已超时"，避免真等 15 分钟。
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

tmp = Path(tempfile.gettempdir()) / "zju1-expire.db"
for s in ("", "-wal", "-shm"):
    p = Path(str(tmp) + s)
    if p.exists():
        p.unlink()
os.environ["ZJU1_DB_PATH"] = str(tmp)

sys.path.insert(0, r"C:\Users\657165\Desktop\软件工程\zju1-appointment\backend")

from database import connect, init_db, now_iso  # noqa: E402
from seed import seed_database  # noqa: E402
from services import (  # noqa: E402
    BizError, book_appointment, expire_unpaid_appointments, is_payment_expired,
)

init_db(force=True)
seed_database(reset=True)

fails = []


def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(label)


# ---------- 1. is_payment_expired 纯函数 ----------
fresh = now_iso()
old = (datetime.utcnow() - timedelta(minutes=20)).isoformat(timespec="milliseconds") + "Z"
check("刚创建未超时", is_payment_expired(fresh) is False)
check("20 分钟前已超时", is_payment_expired(old) is True)
check("非法时间返回 False", is_payment_expired("not-a-time") is False)

# ---------- 2. 造一个超时未支付的预约 ----------
conn = connect()
s = conn.execute(
    """SELECT s.schedule_id, s.version, s.remain_count, sl.slot_id
       FROM t_schedule s JOIN t_slot sl ON sl.schedule_id=s.schedule_id
       WHERE s.remain_count>0 AND sl.slot_status='0'
       ORDER BY s.schedule_id, sl.slot_no LIMIT 1"""
).fetchone()
conn.close()

sid, ver, remain, slot_id = s["schedule_id"], s["version"], s["remain_count"], s["slot_id"]
ap = book_appointment({
    "patient_id": "P20260001", "schedule_id": sid,
    "slot_id": slot_id, "version": ver,
})
check("预约创建（待支付）", ap["pay_status"] == "0")

conn = connect()
after_book_remain = conn.execute(
    "SELECT remain_count FROM t_schedule WHERE schedule_id=?", (sid,)
).fetchone()[0]
check("预约后 remain 减 1", after_book_remain == remain - 1, after_book_remain)

# 把 appoint_time 改成 20 分钟前，模拟超时
old_ts = (datetime.utcnow() - timedelta(minutes=20)).isoformat(timespec="milliseconds") + "Z"
conn.execute("UPDATE t_appointment SET appoint_time=? WHERE appointment_id=?",
             (old_ts, ap["appointment_id"]))
conn.commit()

# ---------- 3. 惰性校验：按排班清理应立即生效 ----------
n = expire_unpaid_appointments(schedule_id=sid)
check("惰性清理该排班 → 释放 1 条", n == 1, n)

conn = connect()
row = conn.execute("SELECT * FROM t_appointment WHERE appointment_id=?",
                   (ap["appointment_id"],)).fetchone()
check("预约状态变为已取消", row["appoint_status"] == "1", row["appoint_status"])
check("取消原因=超时未支付", row["cancel_reason"] == "超时未支付自动取消", row["cancel_reason"])

slot = conn.execute("SELECT * FROM t_slot WHERE slot_id=?", (slot_id,)).fetchone()
check("号源已释放（status=0）", slot["slot_status"] == "0", slot["slot_status"])
check("号源 appointment_id 已清空", slot["appointment_id"] is None, slot["appointment_id"])

sched = conn.execute("SELECT * FROM t_schedule WHERE schedule_id=?", (sid,)).fetchone()
check("排班 remain 已回补", sched["remain_count"] == remain, sched["remain_count"])

cxl = conn.execute("SELECT * FROM t_cancel_record WHERE appointment_id=?",
                   (ap["appointment_id"],)).fetchone()
check("生成取消记录(operator=system)", cxl and cxl["operator"] == "system",
      cxl["operator"] if cxl else None)
check("release_flag=1（号源已回补）", cxl["release_flag"] == "1", cxl["release_flag"])
check("refund_flag=0（未支付无需退费）", cxl["refund_flag"] == "0", cxl["refund_flag"])
conn.close()

# ---------- 4. 未超时的不该被清理 ----------
conn = connect()
s2 = conn.execute(
    """SELECT s.schedule_id, s.version, s.remain_count, sl.slot_id
       FROM t_schedule s JOIN t_slot sl ON sl.schedule_id=s.schedule_id
       WHERE s.remain_count>0 AND sl.slot_status='0' AND s.schedule_id<>?
       ORDER BY s.schedule_id, sl.slot_no LIMIT 1""", (sid,)
).fetchone()
conn.close()
ap2 = book_appointment({
    "patient_id": "P20260002", "schedule_id": s2["schedule_id"],
    "slot_id": s2["slot_id"], "version": s2["version"],
})
n2 = expire_unpaid_appointments(schedule_id=s2["schedule_id"])
check("未超时的预约不被清理", n2 == 0, n2)
conn = connect()
still = conn.execute("SELECT pay_status, appoint_status FROM t_appointment WHERE appointment_id=?",
                     (ap2["appointment_id"],)).fetchone()
check("未超时预约仍是待支付", still["pay_status"] == "0" and still["appoint_status"] == "0",
      dict(still))

# ---------- 5. 全局兜底清理 ----------
old_ts = (datetime.utcnow() - timedelta(minutes=30)).isoformat(timespec="milliseconds") + "Z"
conn.execute("UPDATE t_appointment SET appoint_time=? WHERE appointment_id=?",
             (old_ts, ap2["appointment_id"]))
conn.commit()
conn.close()

n3 = expire_unpaid_appointments()   # 不传 schedule_id = 全局
check("全局兜底清理 → 释放 1 条", n3 == 1, n3)

# ---------- 6. 抢号时的惰性释放 ----------
conn = connect()
s3 = conn.execute(
    """SELECT s.schedule_id, s.version, s.remain_count, sl.slot_id
       FROM t_schedule s JOIN t_slot sl ON sl.schedule_id=s.schedule_id
       WHERE s.remain_count>0 AND sl.slot_status='0' AND s.schedule_id NOT IN (?,?)
       ORDER BY s.schedule_id, sl.slot_no LIMIT 1""",
    (sid, s2["schedule_id"]),
).fetchone()
conn.close()
ap3 = book_appointment({
    "patient_id": "P20260001", "schedule_id": s3["schedule_id"],
    "slot_id": s3["slot_id"], "version": s3["version"],
})
# 标记为超时
conn = connect()
conn.execute("UPDATE t_appointment SET appoint_time=? WHERE appointment_id=?",
             (old_ts, ap3["appointment_id"]))
conn.commit()
sched_now = conn.execute("SELECT version, remain_count FROM t_schedule WHERE schedule_id=?",
                         (s3["schedule_id"],)).fetchone()
conn.close()

# 另一个就诊人尝试抢同一个号源 —— 应触发惰性释放后成功
ap4 = book_appointment({
    "patient_id": "P20260002", "schedule_id": s3["schedule_id"],
    "slot_id": s3["slot_id"], "version": sched_now["version"],
})
check("超时号源被惰性释放后可被他人抢到", ap4["patient_id"] == "P20260002", ap4["patient_id"])
check("新预约是待支付状态", ap4["pay_status"] == "0")

conn = connect()
old_ap = conn.execute("SELECT appoint_status, cancel_reason FROM t_appointment WHERE appointment_id=?",
                      (ap3["appointment_id"],)).fetchone()
check("原超时预约已被作废", old_ap["appoint_status"] == "1", dict(old_ap))
check("作废原因正确", old_ap["cancel_reason"] == "超时未支付自动取消", old_ap["cancel_reason"])
new_slot = conn.execute("SELECT slot_status, appointment_id FROM t_slot WHERE slot_id=?",
                        (s3["slot_id"],)).fetchone()
check("号源现由新预约占用", new_slot["slot_status"] == "1"
      and new_slot["appointment_id"] == ap4["appointment_id"], dict(new_slot))
conn.close()

print()
if fails:
    print(f"共 {len(fails)} 项失败：")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("EXPIRE E2E ALL PASSED")
