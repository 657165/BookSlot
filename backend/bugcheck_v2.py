"""针对 v2 破坏性更新后的两端 bug 排查（真实 HTTP，经 Vite 代理）。

重点检查：
1. /appointments 列表（曾因 JOIN t_schedule 取 slot_time 报 500）
2. 预约 → 列表 → 详情 → 取消 全链路
3. 管理端接口是否受模型变更影响
4. 就诊人增改（relation 走绑定表）
"""
import json
import urllib.request
import urllib.error

PAT = "http://localhost:5000/api"
ADM = "http://localhost:4000"


def req(url, method="GET", body=None, token=None, base=""):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(base + url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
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
    tag = "PASS" if cond else "FAIL"
    print(f"{tag} {label}" + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(label)


# ---------- 患者端 ----------
st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"}, base=PAT)
check("患者登录", st == 200, st)
tok = login["token"]

st, bs = req("/bootstrap", token=tok, base=PAT)
check("bootstrap", st == 200, st)

# 只选就诊日晚于今天的排班，且排除该患者已有有效预约的排班（避免 DUPLICATE）
import datetime as _dt  # noqa: E402
_today = _dt.datetime.now().date().isoformat()
_, _mine = req("/appointments?patient_id=P20260001", token=tok, base=PAT)
_busy = {a["schedule_id"] for a in (_mine or []) if a["appoint_status"] == "0"}
sched = next(
    x for x in bs["t_schedule"]
    if int(x["remain_count"]) > 0
    and (x.get("visit_date") or "") > _today
    and x["schedule_id"] not in _busy
)

# 1. /appointments 列表（bug1）
st, appts = req("/appointments", token=tok, base=PAT)
check("GET /appointments（原 500）", st == 200, f"{st} {appts if st != 200 else ''}")

# 2. 预约
st, slots = req(f"/slots?schedule_id={sched['schedule_id']}&only_available=true", token=tok, base=PAT)
slot = slots[0]
st, ap = req("/appointments", "POST", {
    "patient_id": "P20260001", "schedule_id": sched["schedule_id"],
    "slot_id": slot["slot_id"], "slot_version": int(slot.get("version") or 1), "channel": "1",
}, token=tok, base=PAT)
check("创建预约", st == 201, f"{st} {ap if st != 201 else ''}")
apid = ap["appointment_id"] if st == 201 else None

# 3. 列表带 slot_time / doctor_name
st, appts = req("/appointments", token=tok, base=PAT)
check("预约列表返回数据", st == 200 and len(appts) >= 1, st)
if st == 200 and appts:
    a0 = appts[0]
    check("含 slot_time", bool(a0.get("slot_time")), a0.get("slot_time"))
    check("含 doctor_name/dept_name/campus_name",
          all(a0.get(k) for k in ("doctor_name", "dept_name", "campus_name")))

# 4. 详情
st, detail = req(f"/appointments/{apid}", token=tok, base=PAT)
check("预约详情", st == 200 and detail["appoint_status"] == "0", st)

# 5. 取消
st, c = req(f"/appointments/{apid}/cancel", "POST", {"reason": "bugcheck"}, token=tok, base=PAT)
check("取消预约", st == 200 and c.get("ok"), f"{st} {c}")

# 6. 取消记录
st, recs = req("/cancel-records", token=tok, base=PAT)
check("/cancel-records", st == 200, st)

# 7. 就诊人 + 绑定的 relation / card
st, pats = req("/patients", token=tok, base=PAT)
check("/patients 返回 2 人", st == 200 and len(pats) == 2, len(pats) if st == 200 else st)
if st == 200:
    p0 = pats[0]
    check("/patients 带 relation", "relation" in p0, p0.get("relation"))
    check("/patients 带 card", p0.get("card") and p0["card"].get("card_no"))

# 8. 新增就诊人（走 person + bind）
st, newp = req("/patients", "POST", {
    "patient_name": "排查家属", "id_card_no": "110101198808081235",
    "phone": "18800006362", "relation": "2",
}, token=tok, base=PAT)
check("新增就诊人", st == 201, f"{st} {newp if st != 201 else ''}")
npid = newp.get("patient_id") if st == 201 else None

# 9. 修改就诊人（改 relation 走绑定）
if npid:
    st, upd = req(f"/patients/{npid}", "PUT", {"relation": "3", "phone": "18800006362"},
                  token=tok, base=PAT)
    check("修改就诊人 relation", st == 200 and upd.get("relation") == "3", f"{st} {upd}")

# 10. 设为默认
if npid:
    st, d = req(f"/patients/{npid}/default", "POST", token=tok, base=PAT)
    check("设为默认就诊人", st == 200, st)
    st, bs2 = req("/bootstrap", token=tok, base=PAT)
    check("默认已切换", bs2["currentPatientId"] == npid, bs2["currentPatientId"])

# 11. 消息已读
st, notis = req("/notifications", token=tok, base=PAT)
check("/notifications", st == 200, st)
if st == 200 and notis:
    st, _ = req(f"/notifications/{notis[0]['msg_id']}/read", "POST", {"read_flag": "1"},
                token=tok, base=PAT)
    check("消息标记已读", st == 200, st)
    st, _ = req("/notifications/read-all?patient_id=P20260001", "POST", token=tok, base=PAT)
    check("全部已读", st == 200, st)

# 12. 操作日志
st, logs = req("/operation-logs", token=tok, base=PAT)
check("/operation-logs", st == 200, st)

# ---------- 管理端 ----------
st, alogin = req("/admin/auth/login", "POST", {"username": "admin", "password": "admin123"}, base=ADM)
check("管理员登录", st == 200, st)
atok = alogin["token"] if st == 200 else None

st, acat = req("/admin/catalog", token=atok, base=ADM)
check("管理端 catalog", st == 200 and len(acat["doctors"]) == 42, st)

st, astat = req("/admin/stats", token=atok, base=ADM)
check("管理端 stats", st == 200, astat)

# 动态取明天（种子从明天起放号，硬编码日期会随运行时间失效）
_tmr = (_dt.datetime.now().date() + _dt.timedelta(days=1)).isoformat()
st, asched = req(f"/admin/schedules?date_from={_tmr}&date_to={_tmr}", token=atok, base=ADM)
check("管理端排班查询", st == 200 and len(asched) > 0, f"{st} {len(asched) if st == 200 else chr(45)}")

# 管理端预约统计是否受模型变更影响
check("stats 含 appointments 字段", "appointments" in (astat or {}), (astat or {}).keys())

print()
if fails:
    print(f"共 {len(fails)} 项失败：")
    for f in fails:
        print("  -", f)
else:
    print("全部检查项 PASS")
