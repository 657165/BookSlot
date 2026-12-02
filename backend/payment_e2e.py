"""支付流程端到端验证（微信 / 支付宝）。"""
import json
import urllib.error
import urllib.request

PAT = "http://localhost:5000/api"


def req(p, m="GET", b=None, t=None):
    d = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(PAT + p, data=d, method=m)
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


fails = []


def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(label)


st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
tok = login["token"]
st, bs = req("/bootstrap", t=tok)


def find_avail(exclude=()):
    """只选就诊日晚于今天的排班：当天排班在 00:00 后已不可预约/支付。"""
    from datetime import datetime as _dt
    today = _dt.now().date().isoformat()
    for s in bs["t_schedule"]:
        if s["schedule_id"] in exclude:
            continue
        if int(s["remain_count"]) <= 0:
            continue
        if (s.get("visit_date") or "") <= today:
            continue
        _, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok)
        if slots:
            return s, slots[0]
    raise SystemExit("no available slot (需要就诊日晚于今天)")


# ---------- 1. 预约后应为「待支付」 ----------
s1, sl1 = find_avail()
st, ap1 = req("/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": s1["schedule_id"],
    "slot_id": sl1["slot_id"], "slot_version": int(sl1.get("version") or 1), "channel": "1",
}, tok)
check("预约创建 201", st == 201, st)
check("预约后 pay_status='0'（待支付）", ap1.get("pay_status") == "0", ap1.get("pay_status"))

# 待支付不应有支付流水
st, detail = req(f"/appointments/{ap1['appointment_id']}", t=tok)
check("待支付无资金流水", detail.get("payments") == [], detail.get("payments"))

# ---------- 2. 微信支付 ----------
st, pay1 = req(f"/appointments/{ap1['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
check("微信支付成功", st == 200 and pay1.get("ok"), f"{st} {pay1}")
check("返回 pay_status='1'", pay1.get("pay_status") == "1", pay1.get("pay_status"))
check("返回渠道=微信(1)", pay1.get("pay_channel") == "1")
check("返回交易号", bool(pay1.get("trade_no")), pay1.get("trade_no"))

st, detail = req(f"/appointments/{ap1['appointment_id']}", t=tok)
pays = detail.get("payments") or []
check("已生成支付流水", len(pays) == 1, len(pays))
if pays:
    check("流水渠道=微信", pays[0]["pay_channel"] == "1", pays[0]["pay_channel"])
    check("流水金额正确", float(pays[0]["pay_amount"]) == float(ap1["reg_fee"]), pays[0]["pay_amount"])
    check("流水状态=成功", pays[0]["pay_status"] == "1")

# ---------- 3. 重复支付应拒绝 ----------
st, dup = req(f"/appointments/{ap1['appointment_id']}/pay", "POST", {"pay_channel": "1"}, tok)
check("重复支付被拒 409", st == 409 and dup["detail"]["code"] == "ALREADY_PAID", f"{st} {dup}")

# ---------- 4. 支付宝支付（第二个预约） ----------
# 排除 P20260002 已有有效预约的排班，避免 DUPLICATE
_, existing = req("/appointments?patient_id=P20260002", t=tok)
_busy = {a["schedule_id"] for a in (existing or []) if a["appoint_status"] == "0"}
s2, sl2 = find_avail(exclude=(s1["schedule_id"],) + tuple(_busy))

st, ap2 = req("/appointments", "POST", {
    "patient_id": "P20260002", "schedule_id": s2["schedule_id"],
    "slot_id": sl2["slot_id"], "slot_version": int(sl2.get("version") or 1), "channel": "1",
}, tok)
check("第二个预约创建", st == 201, st)
st, pay2 = req(f"/appointments/{ap2['appointment_id']}/pay", "POST", {"pay_channel": "2"}, tok)
check("支付宝支付成功", st == 200 and pay2.get("pay_channel") == "2", f"{st} {pay2}")
st, d2 = req(f"/appointments/{ap2['appointment_id']}", t=tok)
check("流水渠道=支付宝(2)", d2["payments"][0]["pay_channel"] == "2")

# ---------- 5. 非法渠道 ----------
s3 = None
for s in bs["t_schedule"]:
    if s["schedule_id"] in (s1["schedule_id"], s2["schedule_id"]) or int(s["remain_count"]) <= 0:
        continue
    _, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok)
    if slots:
        s3, sl3 = s, slots[0]
        break
st, ap3 = req("/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": s3["schedule_id"],
    "slot_id": sl3["slot_id"], "slot_version": int(sl3.get("version") or 1), "channel": "1",
}, tok)
st, bad = req(f"/appointments/{ap3['appointment_id']}/pay", "POST", {"pay_channel": "3"}, tok)
check("非法渠道(3) 被拒 400", st == 400 and bad["detail"]["code"] == "BAD_CHANNEL", f"{st} {bad}")

# ---------- 6. 已支付预约取消 → 应退费 ----------
st, cxl = req(f"/appointments/{ap1['appointment_id']}/cancel", "POST", {"reason": "测试退款"}, tok)
check("已支付预约可取消", st == 200, f"{st} {cxl}")
st, d3 = req(f"/appointments/{ap1['appointment_id']}", t=tok)
check("取消后 pay_status='2'（已退费）", d3["pay_status"] == "2", d3["pay_status"])
refunds = [p for p in d3["payments"] if p["pay_type"] == "2"]
check("生成退费流水", len(refunds) == 1, len(refunds))
if refunds:
    check("退费渠道沿用微信", refunds[0]["pay_channel"] == "1", refunds[0]["pay_channel"])
    check("退费金额=挂号费", float(refunds[0]["refund_amount"]) == float(ap1["reg_fee"]),
          refunds[0]["refund_amount"])

# ---------- 7. 待支付预约取消 → 不应退费 ----------
st, cxl2 = req(f"/appointments/{ap3['appointment_id']}/cancel", "POST", {"reason": "未支付取消"}, tok)
check("待支付预约可取消", st == 200, f"{st} {cxl2}")
st, d4 = req(f"/appointments/{ap3['appointment_id']}", t=tok)
check("待支付取消不产生退费流水",
      [p for p in d4["payments"] if p["pay_type"] == "2"] == [], d4["payments"])

print()
if fails:
    print(f"共 {len(fails)} 项失败：")
    for f in fails:
        print("  -", f)
else:
    print("PAYMENT E2E ALL PASSED")
