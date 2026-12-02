"""检查预约后的支付状态：pay_status 与 t_payment 流水是否一致。"""
import json
import urllib.error
import urllib.request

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
        return e.code, e.read().decode()


st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
tok = login["token"]

st, bs = req("/bootstrap", t=tok)
s = next(x for x in bs["t_schedule"] if int(x["remain_count"]) > 0)
st, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok)
sl = slots[0]

st, ap = req("/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": s["schedule_id"],
    "slot_id": sl["slot_id"], "version": int(s["version"]), "channel": "1",
}, tok)

print("=== 预约单返回的关键字段 ===")
for k in ("appointment_id", "appoint_status", "pay_status", "reg_fee", "card_id"):
    print(f"  {k:16} = {ap.get(k)}")
print()
print("=== 支付状态含义 ===")
print("  appoint_status=0  -> 待就诊（预约成功）")
print("  pay_status=3      -> 无需支付")
print()
print("=== 该预约是否生成支付流水？ ===")
import sys
sys.path.insert(0, r"C:\Users\657165\Desktop\软件工程\zju1-appointment\backend")
from database import connect
c = connect()
rows = c.execute(
    "SELECT pay_id, pay_type, pay_amount, pay_status, pay_time, trade_no "
    "FROM t_payment WHERE appointment_id=?", (ap["appointment_id"],)
).fetchall()
if rows:
    for r in rows:
        print(f"  {r['pay_id']}  type={r['pay_type']}  amount={r['pay_amount']}  "
              f"status={r['pay_status']}  time={r['pay_time']}")
else:
    print("  无支付流水")
print()
print("=== 前端有没有支付页面？ ===")
import os
pages = os.path.join(r"C:\Users\657165\Desktop\软件工程\zju1-appointment\src", "pages")
names = sorted(d for d in os.listdir(pages) if os.path.isdir(os.path.join(pages, d)))
print("  页面列表:", ", ".join(names))
print("  含 pay/payment 关键字的页面:", [n for n in names if "pay" in n.lower()] or "无")
c.close()
