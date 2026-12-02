"""验证支付超时与页面刷新相关的后端行为。

覆盖：
1. 超时未支付 → 支付返回 PAY_TIMEOUT（而非笼统的 TIMEOUT/STATUS）
2. 超时未支付但未触发兜底 → 仍拒绝支付（不依赖兜底任务）
3. 正常未超时 → 支付成功
4. 就诊日已过 → TIMEOUT
"""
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

fails = []


def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(label)


st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
tok = login["token"]
st, bs = req("/bootstrap", t=tok)


def fresh_slot(exclude=()):
    """只选「就诊日 > 今天」的排班：当天排班在 00:00 后已不可支付（符合业务规则）。"""
    today = datetime.now().date().isoformat()
    for x in bs["t_schedule"]:
        if x["schedule_id"] in exclude:
            continue
        if int(x["remain_count"]) <= 0:
            continue
        if (x.get("visit_date") or "") <= today:   # 跳过今天及更早
            continue
        _, sl = req(f"/slots?schedule_id={x['schedule_id']}&only_available=true", t=tok)
        if sl:
            return x, sl[0]
    raise SystemExit("无可用号源（需要就诊日晚于今天）")


def book(patient_id, sched, slot):
    st, ap = req("/appointments", "POST", {
        "patient_id": patient_id, "schedule_id": sched["schedule_id"],
        "slot_id": slot["slot_id"], "slot_version": int(slot.get("version") or 1),
        "channel": "1",
    }, tok)
    assert st == 201, (st, ap)
    return ap


def age_appointment(appt_id, minutes_ago):
    old = (datetime.utcnow() - timedelta(minutes=minutes_ago)).isoformat(
        timespec="milliseconds") + "Z"
    c = connect()
    c.execute("UPDATE t_appointment SET appoint_time=? WHERE appointment_id=?", (old, appt_id))
    c.commit()
    c.close()


# ---------- 1. 超时未支付 → PAY_TIMEOUT（不触发兜底） ----------
s1, sl1 = fresh_slot()
ap1 = book("P20260001", s1, sl1)
age_appointment(ap1["appointment_id"], 20)   # 20 分钟前，超时

# 故意不查 /slots（不触发惰性清理），直接支付
st, r1 = req(f"/appointments/{ap1['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
check("超时未支付直接支付 → 409", st == 409, st)
check("错误码 PAY_TIMEOUT", isinstance(r1, dict) and r1.get("detail", {}).get("code") == "PAY_TIMEOUT",
      r1)
check("提示含「15 分钟」与「号源已释放」",
      "15" in str(r1) and "释放" in str(r1), r1)

# 超时支付不得产生流水
c = connect()
pays = c.execute("SELECT COUNT(*) FROM t_payment WHERE appointment_id=?",
                 (ap1["appointment_id"],)).fetchone()[0]
c.close()
check("超时支付未生成资金流水", pays == 0, pays)

# 预约仍为待支付（未被兜底清理前）
c = connect()
row = c.execute("SELECT pay_status, appoint_status FROM t_appointment WHERE appointment_id=?",
                (ap1["appointment_id"],)).fetchone()
c.close()
check("超时但未清理时预约仍是待支付", row["pay_status"] == "0" and row["appoint_status"] == "0",
      dict(row))

# ---------- 2. 正常未超时 → 支付成功 ----------
s2, sl2 = fresh_slot(exclude=(s1["schedule_id"],))
ap2 = book("P20260002", s2, sl2)
st, r2 = req(f"/appointments/{ap2['appointment_id']}/pay", "POST", {"pay_channel": "2"}, tok)
check("未超时可正常支付", st == 200 and r2.get("ok"), f"{st} {r2}")
check("支付渠道正确", r2.get("pay_channel") == "2", r2.get("pay_channel"))

# ---------- 3. 边界：14 分 59 秒仍可支付 ----------
s3, sl3 = fresh_slot(exclude=(s1["schedule_id"], s2["schedule_id"]))
ap3 = book("P20260001", s3, sl3)
age_appointment(ap3["appointment_id"], 14)   # 14 分钟，未超时
st, r3 = req(f"/appointments/{ap3['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
check("14 分钟内可支付（边界内）", st == 200 and r3.get("ok"), f"{st} {r3}")

# ---------- 4. 就诊日已过 → TIMEOUT ----------
s4, sl4 = fresh_slot(exclude=(s1["schedule_id"], s2["schedule_id"], s3["schedule_id"]))
ap4 = book("P20260001", s4, sl4)
c = connect()
# 把就诊日改成昨天
c.execute("UPDATE t_appointment SET visit_date=date('now','-1 day') WHERE appointment_id=?",
          (ap4["appointment_id"],))
c.commit()
c.close()
st, r4 = req(f"/appointments/{ap4['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
check("就诊日已过 → 409", st == 409, st)
check("错误码 TIMEOUT 或 PAY_TIMEOUT",
      isinstance(r4, dict) and r4.get("detail", {}).get("code") in ("TIMEOUT", "PAY_TIMEOUT"), r4)

print()
if fails:
    print(f"共 {len(fails)} 项失败：")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("PAY TIMEOUT E2E ALL PASSED")
