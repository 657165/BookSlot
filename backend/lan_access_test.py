"""验证经局域网 IP（非回环）访问时，完整业务链路是否可用。"""
import json
import urllib.error
import urllib.request

HOST = "192.168.126.126"
PAT = f"http://{HOST}:5000/api"     # 前端代理 → 后端
ADM = f"http://{HOST}:4000"          # 管理端
DIRECT = f"http://{HOST}:8000"       # 直连后端


def req(url, m="GET", b=None, t=None):
    d = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(url, data=d, method=m)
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


# 1. 经前端代理登录（模拟浏览器真实路径）
st, login = req(f"{PAT}/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
check("经代理登录", st == 200, st)
tok = login.get("token") if st == 200 else None

# 2. 直连后端登录（验证 0.0.0.0 绑定）
st2, login2 = req(f"{DIRECT}/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
check("直连 8000 登录", st2 == 200, st2)

# 3. 经代理拉 bootstrap
st, bs = req(f"{PAT}/bootstrap", t=tok)
check("经代理 bootstrap", st == 200, st)
check("就诊人 2 名", len(bs.get("t_patient", [])) == 2, len(bs.get("t_patient", [])))
check("排班 504", len(bs.get("t_schedule", [])) == 504)

# 4. 预约链路
import datetime as _dt
today = _dt.datetime.now().date().isoformat()
busy = {a["schedule_id"] for a in bs["t_appointment"]
        if a["appoint_status"] == "0" and a["patient_id"] == "P20260001"}
target = None
for s in bs["t_schedule"]:
    if int(s["remain_count"]) <= 0 or s["visit_date"] <= today or s["schedule_id"] in busy:
        continue
    _, slots = req(f"{PAT}/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok)
    if slots:
        target = (s, slots[0])
        break
check("找到可约号源", target is not None)
s, sl = target

st, ap = req(f"{PAT}/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": s["schedule_id"],
    "slot_id": sl["slot_id"], "slot_version": int(sl.get("version") or 1), "channel": "1",
}, tok)
check("经代理创建预约", st == 201, st)
check("待支付", ap.get("pay_status") == "0")

st, pay = req(f"{PAT}/appointments/{ap['appointment_id']}/pay", "POST", {"pay_channel": "2"}, tok)
check("经代理支付宝支付", st == 200 and pay.get("channel", pay.get("pay_channel")) == "2",
      f"{st} {pay}")

st, det = req(f"{PAT}/appointments/{ap['appointment_id']}", t=tok)
check("详情含流水", len(det.get("payments") or []) == 1)

# 5. 管理端（非回环）
st, al = req(f"{ADM}/admin/auth/login", "POST", {"username": "admin", "password": "admin123"})
check("管理端登录（局域网）", st == 200, st)
atok = al["token"]

st, stats = req(f"{ADM}/admin/stats", t=atok)
check("管理端 stats", st == 200, stats)

# 6. 鉴权仍生效
st, _ = req(f"{PAT}/bootstrap")
check("未登录 401", st == 401, st)
st, _ = req(f"{ADM}/admin/stats")
check("管理端未登录 401", st == 401, st)

# 7. 清理：取消刚创建的预约
st, _ = req(f"{PAT}/appointments/{ap['appointment_id']}/cancel", "POST", {"reason": "局域网验证"}, tok)
check("清理测试预约", st == 200, st)

print()
if fails:
    print(f"共 {len(fails)} 项失败：")
    for f in fails:
        print("  -", f)
    raise SystemExit(1)
print("LAN ACCESS ALL PASSED")
