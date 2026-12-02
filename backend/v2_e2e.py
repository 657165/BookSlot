"""新数据模型端到端验证（t_account / t_account_patient / 一人一卡）。

覆盖用户确认的核心规则：
1. 身份证一人一账号；重复身份证不能注册
2. 一人仅一张就诊卡；注册/新增自动发卡或复用已有卡
3. 家属先被代建，本人后来注册可继承同一就诊人与其卡
4. 一个账号只有一个「本人」，DB 层部分唯一索引兜底
5. 跨账号数据隔离
"""
import os
import tempfile
from pathlib import Path

tmpdb = Path(tempfile.gettempdir()) / "zju1-v2-e2e.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(tmpdb) + suffix)
    if p.exists():
        p.unlink()
os.environ["ZJU1_DB_PATH"] = str(tmpdb)

from fastapi.testclient import TestClient  # noqa: E402
import app as patient_app  # noqa: E402
from database import connect, init_db  # noqa: E402
from seed import seed_database  # noqa: E402

init_db(force=True)
seed_database(reset=True)
c = TestClient(patient_app.app)


def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (("  " + str(extra)) if extra else ""))
    if not cond:
        raise SystemExit(1)


def vid(seed17):
    w = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    ck = "10X98765432"
    return seed17 + ck[sum(int(seed17[i]) * w[i] for i in range(17)) % 11]


# ---------- 1. 演示账号登录（迁移后模型） ----------
r = c.post("/auth/login", json={"account_no": "18800006362", "password": "123456"})
check("演示账号登录 → 200", r.status_code == 200, r.json())
A = {"Authorization": "Bearer " + r.json()["token"]}

bs = c.get("/bootstrap", headers=A).json()
check("bootstrap 返回 2 名就诊人", len(bs["t_patient"]) == 2, len(bs["t_patient"]))
check("每人带 relation 与 card", all("relation" in p and "card" in p for p in bs["t_patient"]))
check("默认就诊人是李媛", bs["currentPatientId"] == "P20260001")
check("就诊卡一人一张", len(bs["t_patient_card"]) == 2)
for p in bs["t_patient"]:
    check(f"{p['patient_name']} 有卡号", p["card"] and p["card"]["card_no"].startswith("KA"),
          p["card"]["card_no"] if p["card"] else None)

# 卡号格式：KA + 2位院区 + 8位日期 + 6位流水
import re  # noqa: E402
for p in bs["t_patient"]:
    check(f"卡号格式规范 {p['card']['card_no']}",
          bool(re.fullmatch(r"KA[A-Z]{2}\d{8}\d{6}", p["card"]["card_no"])))

# ---------- 2. 家属先被代建，本人后来注册 → 继承同一就诊人 + 同一张卡 ----------
fam_id_card = "330102201805123311"   # 李小宝（家属，已在李媛账号下）
fam_card_before = next(p["card"]["card_no"] for p in bs["t_patient"]
                       if p["id_card_no"] == fam_id_card)

r = c.post("/auth/register", json={
    "account_no": "13500006666", "password": "xiaobao123",
    "patient_name": "李小宝", "id_card_no": fam_id_card,
})
check("家属本人注册成功（继承原就诊人）→ 200", r.status_code == 200, r.json())
B = {"Authorization": "Bearer " + r.json()["token"]}
check("注册返回同一个 patient_id", r.json()["patient_id"] == "P20260002", r.json()["patient_id"])

bsB = c.get("/bootstrap", headers=B).json()
check("李小宝账号下只有自己", len(bsB["t_patient"]) == 1, len(bsB["t_patient"]))
check("李小宝在自己账号下 relation=1（本人）", bsB["t_patient"][0]["relation"] == "1")
check("继承同一张就诊卡",
      bsB["t_patient"][0]["card"]["card_no"] == fam_card_before,
      f"{bsB['t_patient'][0]['card']['card_no']} vs {fam_card_before}")
check("李小宝看不到李媛的数据", all(p["patient_id"] != "P20260001" for p in bsB["t_patient"]))

# 李媛账号视角：李小宝仍是家属
bsA2 = c.get("/bootstrap", headers=A).json()
famA = next(p for p in bsA2["t_patient"] if p["patient_id"] == "P20260002")
check("李媛账号下李小宝仍是家属", famA["relation"] == "2", famA["relation"])
check("同一人两账号共享同一张卡",
      famA["card"]["card_no"] == fam_card_before)

# ---------- 3. 身份证一人一账号 ----------
r = c.post("/auth/register", json={
    "account_no": "13500007777", "password": "dup123456",
    "patient_name": "李小宝", "id_card_no": fam_id_card,
})
check("同一身份证再注册 → 409 ID_CARD_EXISTS",
      r.status_code == 409 and r.json()["detail"]["code"] == "ID_CARD_EXISTS", r.json())

# 手机号重复
r = c.post("/auth/register", json={
    "account_no": "18800006362", "password": "abc123456",
    "patient_name": "别人", "id_card_no": vid("11010119920303456"),
})
check("同一手机号再注册 → 409 ACCOUNT_EXISTS",
      r.status_code == 409 and r.json()["detail"]["code"] == "ACCOUNT_EXISTS", r.json())

# ---------- 4. 新增就诊人：自动发卡 / 已有卡则复用 ----------
r = c.post("/patients", headers=A, json={
    "patient_name": "新家属", "id_card_no": vid("11010120150101789"),
    "phone": "18800006362", "relation": "2",
})
check("李媛新增家属 → 201", r.status_code == 201, r.json())
new_pid = r.json()["patient_id"]
check("新增自动发卡", r.json()["card"]["card_no"].startswith("KA"), r.json()["card"])

# 同一身份证在另一账号新增 → 复用同一人同一卡
r2 = c.post("/patients", headers=B, json={
    "patient_name": "新家属", "id_card_no": vid("11010120150101789"),
    "phone": "13500006666", "relation": "3",
})
check("另一账号新增同一人 → 201 且复用同一 patient_id",
      r2.status_code == 201 and r2.json()["patient_id"] == new_pid, r2.json())
check("复用同一张卡", r2.json()["card"]["card_no"] == r.json()["card"]["card_no"])

conn = connect()
n_cards = conn.execute("SELECT COUNT(*) FROM t_patient_card WHERE patient_id=?", (new_pid,)).fetchone()[0]
check("该患者仍只有 1 张卡", n_cards == 1, n_cards)

# ---------- 5. 一个账号只有一个本人（DB 部分唯一索引兜底） ----------
r = c.post("/patients", headers=A, json={
    "patient_name": "冒名本人", "id_card_no": vid("11010119900101999"),
    "phone": "18800006362", "relation": "1",
})
check("重复添加本人 → 409 SELF_EXISTS",
      r.status_code == 409 and r.json()["detail"]["code"] == "SELF_EXISTS", r.json())

idx = conn.execute("SELECT name FROM sqlite_master WHERE type='index' "
                   "AND name='idx_ap_self_unique'").fetchone()
check("部分唯一索引存在（DB 层兜底）", idx is not None, idx["name"] if idx else None)
try:
    conn.execute("INSERT INTO t_account_patient (account_no, patient_id, relation, is_default) "
                 "VALUES ('18800006362','P20260003','1','0')")
    conn.commit()
    check("DB 层拒绝第二个本人", False)
except Exception as e:
    check("DB 层拒绝第二个本人", "UNIQUE" in str(e).upper(), str(e)[:60])

# ---------- 6. 隔离 ----------
r = c.get("/patients/P20260001", headers=B)
check("B 读 A 的就诊人 → 403", r.status_code == 403, r.status_code)
r = c.post("/appointments", headers=B, json={
    "patient_id": "P20260001", "schedule_id": "x", "slot_id": "y", "version": 1})
check("B 用 A 的就诊人挂号 → 403", r.status_code == 403, r.status_code)

# ---------- 7. 找回密码（新表） ----------
r = c.post("/auth/reset-password", json={
    "account_no": "13500006666", "id_card_no": fam_id_card, "new_password": "newpwd888"})
check("找回密码 → 200", r.status_code == 200, r.json())
r = c.post("/auth/login", json={"account_no": "13500006666", "password": "newpwd888"})
check("新密码登录 → 200", r.status_code == 200)

conn.close()
print("\nV2 MODEL E2E ALL PASSED")
