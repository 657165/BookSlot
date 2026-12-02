"""纯号源竞争压测：用多个独立就诊人抢同一号源，排除 DUPLICATE 干扰。

目的：验证"查号源时存在、抢号时被他人占用"这一竞态下，
      乐观锁是否保证绝不超卖（同一号源只能有 1 条有效预约）。
"""
import json
import sys
import threading
import urllib.error
import urllib.request
from datetime import date, timedelta

BACKEND = r"C:\Users\657165\Desktop\软件工程\zju1-appointment\backend"
sys.path.insert(0, BACKEND)

BASE = "http://localhost:5000/api"
CONCURRENCY = 20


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


# ---------- 准备：造 N 个独立就诊人（各自独立账号，避免 DUPLICATE） ----------
from auth import hash_password  # noqa: E402
from card_service import ensure_card_for_patient  # noqa: E402
from database import connect, now_iso, transaction  # noqa: E402
from account_service import bind  # noqa: E402


def vid(seed17):
    w = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    ck = "10X98765432"
    return seed17 + ck[sum(int(seed17[i]) * w[i] for i in range(17)) % 11]


print(f"准备 {CONCURRENCY} 个独立就诊人…")
conn = connect()
tokens = []
with transaction(conn):
    for i in range(CONCURRENCY):
        pid = f"PCC{i:04d}"
        acct = f"1390000{i:04d}"
        idno = vid(f"1101011990{i:02d}01" + "123")[:17]
        idno = vid(idno)
        conn.execute(
            """INSERT OR IGNORE INTO t_patient
               (patient_id, patient_name, id_card_no, phone, gender, birth_date,
                patient_status, create_time) VALUES (?,?,?,?,?,?,?,?)""",
            (pid, f"并发测试{i}", idno, acct, "1", "1990-01-01", "1", now_iso()),
        )
        conn.execute(
            """INSERT OR IGNORE INTO t_account
               (account_no, id_card_no, pwd_hash, account_status, create_time)
               VALUES (?,?,?,?,?)""",
            (acct, idno, hash_password("test123456"), "1", now_iso()),
        )
        bind(conn, account_no=acct, patient_id=pid, relation="1", is_default=True)
        ensure_card_for_patient(conn, pid)
conn.close()

for i in range(CONCURRENCY):
    st, r = req("/auth/login", "POST", {"account_no": f"1390000{i:04d}", "password": "test123456"})
    if st != 200:
        print(f"登录失败 account {i}: {st} {r}")
        sys.exit(1)
    tokens.append(r["token"])
print(f"{len(tokens)} 个账号登录完成\n")

# ---------- 找目标号源 ----------
st, bs = req("/bootstrap", t=tokens[0])
target = None
for s in bs["t_schedule"]:
    if int(s["remain_count"]) <= 0:
        continue
    _, slots = req(f"/slots?schedule_id={s['schedule_id']}&only_available=true", t=tokens[0])
    if slots:
        target = (s, slots[0])
        break
sched, slot = target
print(f"目标: {sched['schedule_id']} / {slot['slot_id']}  version={sched['version']} remain={sched['remain_count']}")
print(f"并发: {CONCURRENCY} 个不同就诊人同时抢同一个号源（版本号与前端一致）\n")

# ---------- 并发抢号 ----------
results = []
lock = threading.Lock()
barrier = threading.Barrier(CONCURRENCY)


def worker(idx):
    barrier.wait()
    body = {
        "patient_id": f"PCC{idx:04d}",
        "schedule_id": sched["schedule_id"],
        "slot_id": slot["slot_id"],
        "slot_version": int(slot.get("version") or 1),   # 全部用同一个（陈旧）版本，最大化竞态
        "channel": "1",
    }
    st, resp = req("/appointments", "POST", body, tokens[idx])
    with lock:
        results.append((idx, st, resp))


ts = [threading.Thread(target=worker, args=(i,)) for i in range(CONCURRENCY)]
for t in ts:
    t.start()
for t in ts:
    t.join()

ok = [(i, r) for i, s, r in results if s == 201]
rejected = [(i, s, r) for i, s, r in results if s != 201]

print(f"成功: {len(ok)}")
print(f"失败: {len(rejected)}")
codes = {}
for i, s, r in rejected:
    c = r.get("detail", {}).get("code") if isinstance(r, dict) else str(r)
    codes[c] = codes.get(c, 0) + 1
print(f"失败原因: {codes}")

# ---------- 校验 ----------
conn = connect()
sl = conn.execute("SELECT slot_status, appointment_id FROM t_slot WHERE slot_id=?",
                  (slot["slot_id"],)).fetchone()
appts = conn.execute(
    "SELECT COUNT(*) FROM t_appointment WHERE slot_id=? AND appoint_status='0'",
    (slot["slot_id"],)).fetchone()[0]
s2 = conn.execute("SELECT booked_count, remain_count FROM t_schedule WHERE schedule_id=?",
                  (sched["schedule_id"],)).fetchone()
conn.close()

print("\n=== 数据库最终状态 ===")
print(f"号源: status={sl['slot_status']} appointment_id={sl['appointment_id']}")
print(f"该号源上的有效预约数: {appts}")
print(f"排班: booked={s2['booked_count']} remain={s2['remain_count']}")
print(f"成功数 vs 预约数: {len(ok)} vs {appts}")

print("\n=== 判定 ===")
fails = []
if len(ok) != 1:
    fails.append(f"应恰好 1 个成功，实际 {len(ok)}")
if appts != 1:
    fails.append(f"号源应只有 1 条有效预约，实际 {appts}（超卖！）")
if len(ok) != appts:
    fails.append(f"成功数与预约数不一致")
if fails:
    for f in fails:
        print("  FAIL:", f)
    sys.exit(1)
print("  PASS: 无超卖，同一个号源严格只被 1 人占用")
