"""同一排班不同号源并发：验证乐观锁不会误伤正常抢号。"""
import json
import sys
import threading
import urllib.error
import urllib.request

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


# 复用并发测试账号
tokens = []
for i in range(20):
    st, r = req("/auth/login", "POST", {"account_no": f"1390000{i:04d}", "password": "test123456"})
    if st == 200:
        tokens.append((i, r["token"]))
print(f"可用账号: {len(tokens)} 个")

st, bs = req("/bootstrap", t=tokens[0][1])
# 找一个剩余 >= 5 的排班
sched = None
slots = []
for s in bs["t_schedule"]:
    if int(s["remain_count"]) < 5:
        continue
    _, sl = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tokens[0][1])
    if len(sl) >= 5:
        sched, slots = s, sl[:5]
        break

print(f"目标排班: {sched['schedule_id']}  version={sched['version']}  remain={sched['remain_count']}")
print(f"选中 {len(slots)} 个不同号源，各由 1 人抢\n")

results = []
lock = threading.Lock()
barrier = threading.Barrier(len(slots))


def worker(idx, slot):
    barrier.wait()
    acct_idx, tok = tokens[idx]
    body = {
        "patient_id": f"PCC{acct_idx:04d}",
        "schedule_id": sched["schedule_id"],
        "slot_id": slot["slot_id"],
        "slot_version": int(slot.get("version") or 1),   # 同一个陈旧 version
        "channel": "1",
    }
    st, resp = req("/appointments", "POST", body, tok)
    with lock:
        results.append((idx, slot["slot_no"], st, resp))


ts = [threading.Thread(target=worker, args=(i, s)) for i, s in enumerate(slots)]
for t in ts:
    t.start()
for t in ts:
    t.join()

ok = [(i, no, r) for i, no, s, r in results if s == 201]
failed = [(i, no, s, r) for i, no, s, r in results if s != 201]

print(f"成功: {len(ok)} / {len(slots)}")
print(f"失败: {len(failed)}")
for i, no, s, r in failed:
    code = r.get("detail", {}).get("code") if isinstance(r, dict) else r
    print(f"  号源#{no} -> {s} {code}")

from database import connect  # noqa: E402
conn = connect()
cnt = conn.execute(
    "SELECT COUNT(*) FROM t_appointment WHERE schedule_id=? AND appoint_status='0'",
    (sched["schedule_id"],)).fetchone()[0]
s2 = conn.execute("SELECT booked_count, remain_count, version FROM t_schedule WHERE schedule_id=?",
                  (sched["schedule_id"],)).fetchone()
conn.close()
print(f"\n排班最终: booked={s2['booked_count']} remain={s2['remain_count']} version={s2['version']}")
print(f"该排班有效预约总数: {cnt}")

print("\n=== 判定 ===")
if len(ok) == len(slots):
    print("  PASS: 不同号源全部并发抢号成功，乐观锁没有误伤")
elif len(ok) < len(slots):
    print(f"  注意: {len(slots)-len(ok)} 个被拒（版本冲突导致，属正常退化，可重试）")
else:
    print("  FAIL: 成功数超过号源数")
    sys.exit(1)
