"""验证：预约单超时后，支付接口返回什么，前端能否感知。"""
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta

BACKEND = r"C:\Users\657165\Desktop\软件工程\zju1-appointment\backend"
sys.path.insert(0, BACKEND)

BASE = "http://localhost:5000/api"


def req(p, m="GET", b=None, t=None):
    d = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(BASE + p, data=d, method=m)
    r.add_header("Content-Type", "application/json")
    if t:
        r.add_header("Authorization", "Bearer " + t)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


from database import connect  # noqa: E402

st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
tok = login["token"]
st, bs = req("/bootstrap", t=tok)

s = next(x for x in bs["t_schedule"] if int(x["remain_count"]) > 0)
_, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok)
sl = slots[0]

st, ap = req("/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": s["schedule_id"],
    "slot_id": sl["slot_id"], "slot_version": int(sl.get("version") or 1), "channel": "1",
}, tok)
print(f"创建预约: {ap['appointment_id']} pay_status={ap['pay_status']}")
print(f"当前时间: {datetime.now().isoformat(timespec='seconds')}")

# 模拟：把它改成 20 分钟前创建（超时），但【不调用】兜底清理
# 这正是用户"一直等到超时"的状态：数据库里还是待支付
old = (datetime.utcnow() - timedelta(minutes=20)).isoformat(timespec="milliseconds") + "Z"
c = connect()
c.execute("UPDATE t_appointment SET appoint_time=? WHERE appointment_id=?",
          (old, ap["appointment_id"]))
c.commit()

row = c.execute("SELECT appoint_status, pay_status, appoint_time FROM t_appointment WHERE appointment_id=?",
                (ap["appointment_id"],)).fetchone()
print(f"模拟超时后 DB 状态: appoint_status={row['appoint_status']} pay_status={row['pay_status']} appoint_time={row['appoint_time']}")
c.close()

# 场景 A：用户直接点支付（未触发任何惰性清理）
print("\n=== 场景A：超时后直接支付（未经 /slots 查询触发惰性清理）===")
st, pay = req(f"/appointments/{ap['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
print(f"  返回: {st} {pay}")

# 场景 B：先查询号源（触发惰性清理），再支付
print("\n=== 场景B：先查号源（触发惰性清理）再支付 ===")
_, slots2 = req(f"/slots?schedule_id={s['schedule_id']}", t=tok)
print(f"  号源 {sl['slot_id']} 当前状态: "
      f"{[x['slot_status'] for x in slots2 if x['slot_id'] == sl['slot_id']]}")
st, pay2 = req(f"/appointments/{ap['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
print(f"  支付返回: {st} {pay2}")

# 场景 C：直接调支付（不查号源，模拟前端"支付页停留很久后点确认"）
print("\n=== 场景C：支付页停留很久（>15分钟）后点确认 ===")
c = connect()
# 再建一笔，改成超时
s3 = None
for x in bs["t_schedule"]:
    if x["schedule_id"] == s["schedule_id"] or int(x["remain_count"]) <= 0:
        continue
    _, sl3 = req(f"/slots?schedule_id={x['schedule_id']}&only_available=true", t=tok)
    if sl3:
        s3, sl3x = x, sl3[0]
        break
st, ap3 = req("/appointments", "POST", {
    "patient_id": "P20260002", "schedule_id": s3["schedule_id"],
    "slot_id": sl3x["slot_id"], "slot_version": int(sl3x.get("version") or 1), "channel": "1",
}, tok)
old = (datetime.utcnow() - timedelta(minutes=20)).isoformat(timespec="milliseconds") + "Z"
c.execute("UPDATE t_appointment SET appoint_time=? WHERE appointment_id=?",
          (old, ap3["appointment_id"]))
c.commit()
c.close()
st, pay3 = req(f"/appointments/{ap3['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
print(f"  支付返回: {st} {pay3}")

print("\n=== 结论 ===")
print("pay_appointment 是否检查超时：", "是" if st != 200 else "否（超时的单仍可支付！）")
