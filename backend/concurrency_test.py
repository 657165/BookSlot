"""并发抢号压测：验证"查号源时存在，抢号时被他人占用"的竞态。

场景：N 个线程同时抢同一个号源，只应成功 1 个，其余必须被拒绝。
通过真实 HTTP（Vite 代理 -> 8000）发起，确保走完整链路。
"""
import json
import threading
import urllib.error
import urllib.request

BASE = "http://localhost:5000/api"
CONCURRENCY = 20          # 并发线程数


def req(p, m="GET", b=None, t=None):
    d = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(BASE + p, data=d, method=m)
    r.add_header("Content-Type", "application/json")
    if t:
        r.add_header("Authorization", "Bearer " + t)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw
    except Exception as e:
        return 0, str(e)


# 登录，拿 token 与可用号源
st, login = req("/auth/login", "POST", {"account_no": "18800006362", "password": "123456"})
tok = login["token"]
st, bs = req("/bootstrap", t=tok)

target = None
for s in bs["t_schedule"]:
    if int(s["remain_count"]) <= 0:
        continue
    _, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tok)
    if len(slots) >= 1:
        target = (s, slots[0])
        break

sched, slot = target
print(f"目标排班: {sched['schedule_id']}  version={sched['version']}  remain={sched['remain_count']}")
print(f"目标号源: {slot['slot_id']}  status={slot['slot_status']}")
print(f"并发线程: {CONCURRENCY} 个，全部抢同一个号源\n")

# 所有线程都用同一个 version（模拟前端页面同时打开）
results = []
lock = threading.Lock()
barrier = threading.Barrier(CONCURRENCY)


def worker(idx):
    barrier.wait()  # 让所有线程同时开跑，最大化竞态
    body = {
        "patient_id": "P20260001" if idx % 2 == 0 else "P20260002",
        "schedule_id": sched["schedule_id"],
        "slot_id": slot["slot_id"],
        "slot_version": int(slot.get("version") or 1),
        "channel": "1",
    }
    st, resp = req("/appointments", "POST", body, tok)
    with lock:
        results.append((idx, st, resp))


threads = [threading.Thread(target=worker, args=(i,)) for i in range(CONCURRENCY)]
for t in threads:
    t.start()
for t in threads:
    t.join()

ok = [(i, r) for i, s, r in results if s == 201]
conflict = [(i, r) for i, s, r in results if s == 409]
other = [(i, s, r) for i, s, r in results if s not in (201, 409)]

print(f"成功(201): {len(ok)}")
print(f"被拒(409): {len(conflict)}")
print(f"其他    : {len(other)}")
if other:
    for i, s, r in other[:5]:
        print(f"  thread#{i} -> {s} {r}")

# 检查失败原因分布
codes = {}
for i, r in conflict:
    c = r.get("detail", {}).get("code") if isinstance(r, dict) else "?"
    codes[c] = codes.get(c, 0) + 1
print(f"拒绝原因分布: {codes}")

# 校验数据库最终状态
print("\n=== 数据库最终状态 ===")
import sys
sys.path.insert(0, r"C:\Users\657165\Desktop\软件工程\zju1-appointment\backend")
from database import connect

c = connect()
sl = c.execute("SELECT slot_status, appointment_id FROM t_slot WHERE slot_id=?",
               (slot["slot_id"],)).fetchone()
s2 = c.execute("SELECT booked_count, remain_count, version FROM t_schedule WHERE schedule_id=?",
               (sched["schedule_id"],)).fetchone()
appts = c.execute(
    "SELECT appointment_id, patient_id FROM t_appointment WHERE slot_id=? AND appoint_status='0'",
    (slot["slot_id"],)).fetchall()
print(f"号源状态: {sl['slot_status']}  appointment_id={sl['appointment_id']}")
print(f"排班: booked={s2['booked_count']} remain={s2['remain_count']} version={s2['version']}")
print(f"该号源上的有效预约数: {len(appts)}  {[dict(a) for a in appts]}")
c.close()

print("\n=== 判定 ===")
fails = []
if len(ok) != 1:
    fails.append(f"应恰好 1 个成功，实际 {len(ok)} 个")
if len(appts) > 1:
    fails.append(f"号源被 {len(appts)} 条预约同时占用（超卖！）")
if sl["slot_status"] != "1":
    fails.append(f"号源状态应为 1，实际 {sl['slot_status']}")
if fails:
    print("FAIL:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("PASS: 并发抢占下恰好 1 人成功，无超卖，无脏数据")
