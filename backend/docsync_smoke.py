"""文档更新后的端到端冒烟：验证系统能正常跑通。"""
import json
import urllib.error
import urllib.request

PAT = "http://localhost:5000/api"
ADM = "http://localhost:4000"


def req(p, m="GET", b=None, t=None, base=""):
    d = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(base + p, data=d, method=m)
    r.add_header("Content-Type", "application/json")
    if t:
        r.add_header("Authorization", "Bearer " + t)
    try:
        with urllib.request.urlopen(r, timeout=25) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


fails = []


def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(label)


# ---------- 患者端 ----------
st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"}, base=PAT)
check("患者登录", st == 200, st)
tok = login["token"]

st, bs = req("/bootstrap", t=tok, base=PAT)
check("bootstrap 200", st == 200, st)
check("就诊人 2 名", len(bs["t_patient"]) == 2, len(bs["t_patient"]))
check("排班 504", len(bs["t_schedule"]) == 504, len(bs["t_schedule"]))
check("号源 3024", len(bs["t_slot"]) == 3024, len(bs["t_slot"]))
check("排班日期在未来",
      all(s["visit_date"] > "2026-12-14" for s in bs["t_schedule"][:5]),
      bs["t_schedule"][0]["visit_date"])

# 预约 → 支付 → 取消 全链路
import datetime as _dt
today = _dt.datetime.now().date().isoformat()
busy = {a["schedule_id"] for a in bs["t_appointment"] if a["appoint_status"] == "0" and a["patient_id"] == "P20260001"}
target = None
for s in bs["t_schedule"]:
    if int(s["remain_count"]) <= 0 or s["visit_date"] <= today or s["schedule_id"] in busy:
        continue
    _, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok, base=PAT)
    if slots:
        target = (s, slots[0])
        break
check("找到可约号源", target is not None)
s, sl = target

st, ap = req("/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": s["schedule_id"],
    "slot_id": sl["slot_id"], "slot_version": int(sl.get("version") or 1), "channel": "1",
}, tok, PAT)
check("创建预约 201", st == 201, st)
check("预约后待支付", ap.get("pay_status") == "0", ap.get("pay_status"))

st, pay = req(f"/appointments/{ap['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok, PAT)
check("微信支付成功", st == 200 and pay.get("ok"), f"{st} {pay}")

st, det = req(f"/appointments/{ap['appointment_id']}", t=tok, base=PAT)
check("详情含支付流水", len(det.get("payments") or []) == 1, len(det.get("payments") or []))
check("pay_status=1", det["pay_status"] == "1")

st, cxl = req(f"/appointments/{ap['appointment_id']}/cancel", "POST", {"reason": "冒烟测试"}, tok, PAT)
check("取消成功", st == 200, st)
st, det2 = req(f"/appointments/{ap['appointment_id']}", t=tok, base=PAT)
check("取消后已退费", det2["pay_status"] == "2", det2["pay_status"])
check("生成退费流水",
      len([p for p in det2["payments"] if p["pay_type"] == "2"]) == 1)

# ---------- 管理端 ----------
st, al = req("/admin/auth/login", "POST", {"username": "admin", "password": "admin123"}, base=ADM)
check("管理员登录", st == 200, st)
atok = al["token"]

st, stats = req("/admin/stats", t=atok, base=ADM)
check("管理端 stats", st == 200, stats)

tmr = (_dt.datetime.now().date() + _dt.timedelta(days=1)).isoformat()
st, sch = req(f"/admin/schedules?date_from={tmr}&date_to={tmr}", t=atok, base=ADM)
check("管理端排班查询", st == 200 and len(sch) > 0, f"{st} {len(sch) if st == 200 else '-'}")

# ---------- 鉴权 ----------
st, _ = req("/bootstrap", base=PAT)
check("未登录 401", st == 401, st)
st, _ = req("/admin/stats", base=ADM)
check("管理端未登录 401", st == 401, st)

print()
if fails:
    print(f"共 {len(fails)} 项失败：")
    for f in fails:
        print("  -", f)
    raise SystemExit(1)
print("DOC-SYNC SMOKE ALL PASSED")
