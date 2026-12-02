"""种子数据迁移：来自前端 src/utils/db.js 的 buildSeed()。

生成 3 院区 / 42 科室 / 42 医生 / 未来 14 天排班与号源 / 2 名演示患者。
排班规则与前端完全一致：轮休、上午下午交替、确定性预占数量。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from auth import hash_password
from card_service import ensure_card_for_patient
from database import connect, now_iso, transaction

# 演示账号密码：患者 18800006362 / 123456；管理员 admin / admin123
DEMO_PATIENT_PASSWORD = "123456"
DEMO_ADMIN_USERNAME = "admin"
DEMO_ADMIN_PASSWORD = "admin123"

# 演示患者（真人可在前端登录的两个）：(patient_id, 姓名, 身份证, 手机, 性别, 生日)
DEMO_PATIENTS = [
    ("P20260001", "李媛", "33010219900615324X", "18800006362", "2", "1990-06-15"),
    ("P20260002", "李小宝", "330102201805123311", "18800006362", "1", "2018-05-12"),
]

# 历史占用号源的"其他患者"：让已占用号源有真实占用者，而不是悬空状态。
# 这些账号不可登录（无 t_account 记录），仅用于让号源/预约/支付三表自洽。
SEED_OCCUPANTS = [
    ("P2026V0001", "C2026V0001"),
    ("P2026V0002", "C2026V0002"),
    ("P2026V0003", "C2026V0003"),
    ("P2026V0004", "C2026V0004"),
]

VIRTUAL_PATIENTS = [
    ("P2026V0001", "赵敏", "330102198503124417", "13800001001", "2", "1985-03-12"),
    ("P2026V0002", "钱伟", "330102197811203355", "13800001002", "1", "1978-11-20"),
    ("P2026V0003", "孙芳", "330102199207158842", "13800001003", "2", "1992-07-15"),
    ("P2026V0004", "李强", "330102196905042219", "13800001004", "1", "1969-05-04"),
]

# [院区, 科室名, 简介, 类型, 医生姓名, 职称, 擅长, 挂号费]
DEPT_SEED = [
    ("QY01", "心血管内科", "冠心病、高血压、心律失常诊治", "2", "王建明", "主任医师", "冠心病介入、高血压", 25),
    ("QY01", "消化内科", "胃肠道、肝胆胰疾病诊治", "2", "李国华", "主任医师", "消化内镜、胃癌早筛", 25),
    ("QY01", "呼吸内科", "呼吸系统常见病与疑难病", "1", "严有福", "主任医师", "慢阻肺、哮喘", 25),
    ("QY01", "神经内科", "脑血管病、神经免疫疾病", "2", "郑海", "副主任医师", "脑卒中、头痛", 18),
    ("QY01", "肝胆胰外科", "肝胆胰肿瘤、肝胰移植", "2", "梁栋", "主任医师", "肝胆胰肿瘤、移植", 25),
    ("QY01", "胃肠外科", "胃肠肿瘤、疝与腹壁外科", "2", "覃越", "主任医师", "胃肠肿瘤、腹腔镜", 25),
    ("QY01", "骨科", "关节、脊柱、创伤骨科", "2", "章宏", "主任医师", "关节置换、运动损伤", 25),
    ("QY01", "妇科", "妇科肿瘤、妇科内分泌", "2", "何静", "主任医师", "妇科肿瘤、内分泌", 25),
    ("QY01", "产科", "高危妊娠、产前诊断", "2", "李央", "副主任医师", "高危妊娠", 18),
    ("QY01", "眼科", "白内障、近视、眼底病", "2", "林琳", "主任医师", "白内障、眼底病", 25),
    ("QY01", "耳鼻喉科", "耳鼻咽喉疾病诊治", "2", "马骏", "副主任医师", "鼻炎、咽喉疾病", 18),
    ("QY01", "皮肤科", "皮肤病与性病诊治", "1", "徐可", "主治医师", "痤疮、湿疹", 12),
    ("QY01", "感染病科", "肝病、感染性疾病诊治", "2", "盛吉芳", "主任医师", "病毒性肝炎、感染病", 25),
    ("QY01", "中医科", "中医内科、中西医结合", "1", "陈夏凉", "副主任医师", "中医内科、调理", 18),
    ("YH01", "心血管内科", "冠心病、高血压、心律失常诊治", "2", "陈丽", "副主任医师", "心律失常、心衰", 18),
    ("YH01", "呼吸内科", "呼吸系统常见病与疑难病", "1", "吴晓", "主治医师", "呼吸道感染", 12),
    ("YH01", "消化内科", "胃肠道、肝胆胰疾病诊治", "2", "周敏", "主治医师", "胃肠疾病", 12),
    ("YH01", "神经内科", "脑血管病、神经免疫疾病", "2", "吴志英", "主任医师", "神经遗传病、脑血管病", 25),
    ("YH01", "肾脏病中心", "肾炎、肾衰竭、血液透析", "2", "陈江华", "主任医师", "慢性肾病、透析", 25),
    ("YH01", "血液科", "血液系统疾病、骨髓移植", "2", "黄河", "主任医师", "白血病、骨髓移植", 25),
    ("YH01", "内分泌科", "糖尿病、甲状腺疾病", "2", "李成江", "副主任医师", "糖尿病、甲状腺", 18),
    ("YH01", "肝胆胰外科", "肝胆胰肿瘤、微创外科", "2", "白莉", "主任医师", "肝胆胰肿瘤", 25),
    ("YH01", "泌尿外科", "泌尿系肿瘤、结石、男科", "2", "夏丹", "主任医师", "泌尿系肿瘤、结石", 25),
    ("YH01", "心脏大血管外科", "心脏瓣膜、大血管手术", "2", "马良", "主任医师", "心脏瓣膜、先心病", 25),
    ("YH01", "神经外科", "颅脑肿瘤、脑血管病", "2", "詹仁", "主任医师", "颅脑肿瘤、脑血管", 25),
    ("YH01", "儿科", "儿童常见病、新生儿疾病", "1", "孙悦", "副主任医师", "儿童呼吸、过敏", 18),
    ("YH01", "生殖医学中心", "辅助生殖、不孕不育", "2", "舒宁", "主任医师", "辅助生殖、不孕症", 25),
    ("YH01", "急诊科", "急诊创伤、急危重症救治", "2", "杨锋", "主任医师", "急诊创伤、颅脑外伤", 25),
    ("ZJ01", "心血管内科", "冠心病、高血压、心律失常诊治", "2", "郭强", "副主任医师", "高血压、冠心病", 18),
    ("ZJ01", "呼吸内科", "呼吸系统常见病与疑难病", "1", "周惠", "副主任医师", "慢性咳嗽、哮喘", 18),
    ("ZJ01", "消化内科", "胃肠道、肝胆胰疾病诊治", "2", "许志朋", "主治医师", "胃肠疾病", 12),
    ("ZJ01", "神经内科", "脑血管病、神经免疫疾病", "2", "陈文斌", "副主任医师", "脑卒中、头晕", 18),
    ("ZJ01", "骨科", "关节、脊柱、创伤骨科", "2", "徐三中", "主任医师", "脊柱、关节", 25),
    ("ZJ01", "眼科", "白内障、近视、眼底病", "2", "崔红", "主任医师", "眼底病、白内障", 25),
    ("ZJ01", "耳鼻喉科", "耳鼻咽喉疾病诊治", "2", "周水", "主任医师", "鼻窦炎、咽喉疾病", 25),
    ("ZJ01", "皮肤科", "皮肤病与性病诊治", "1", "方红", "主任医师", "皮肤病、性病", 25),
    ("ZJ01", "妇科", "妇科肿瘤、妇科内分泌", "2", "王新宇", "主任医师", "妇科肿瘤", 25),
    ("ZJ01", "口腔科", "口腔综合、口腔修复", "2", "朱勇", "主任医师", "口腔修复、种植", 25),
    ("ZJ01", "肿瘤内科", "肿瘤化疗、靶向治疗", "2", "吴福", "主任医师", "肿瘤综合治疗", 25),
    ("ZJ01", "康复医学科", "神经康复、骨关节康复", "1", "范亚蓓", "副主任医师", "神经康复", 18),
    ("ZJ01", "疼痛科", "慢性疼痛诊治", "2", "冯英", "主任医师", "慢性疼痛、神经痛", 25),
    ("ZJ01", "急诊科", "之江院区急诊救治", "2", "蒋猛", "副主任医师", "急诊急救", 18),
]

PERIODS = [
    ("A", ["08:00-08:30", "08:30-09:00", "09:00-09:30", "09:30-10:00", "10:00-10:30", "10:30-11:00"]),
    ("P", ["13:30-14:00", "14:00-14:30", "14:30-15:00", "15:00-15:30", "15:30-16:00", "16:00-16:30"]),
]


def _pad(n: int, length: int) -> str:
    return str(n).zfill(length)


def seed_database(*, reset: bool = False) -> dict:
    """写入种子数据。reset=True 时先清空业务表。返回统计信息。"""
    conn = connect()
    ts = now_iso()
    try:
        with transaction(conn):
            if reset:
                for table in [
                    "t_operation_log", "t_notification", "t_payment", "t_cancel_record",
                    "t_appointment", "t_slot", "t_schedule", "t_patient_card",
                    "t_account_patient", "t_account", "t_patient",
                    "t_admin", "t_doctor", "t_department", "t_campus",
                ]:
                    conn.execute(f"DELETE FROM {table}")

            # 院区
            campuses = [
                ("QY01", "庆春院区", "杭州市上城区庆春路79号", "0571-87236114", "08:00-17:00", "实名预约，提前14天15:00放号。", "1", 1),
                ("YH01", "总部一期（余杭）", "杭州市余杭区文一西路1367号", "0571-87236114", "08:00-17:00", "实名预约，提前14天15:00放号。", "1", 2),
                ("ZJ01", "之江院区", "杭州市西湖区转塘街道梧桐路366号", "0571-87236114", "08:00-17:00", "实名预约，提前14天15:00放号。", "1", 3),
            ]
            conn.executemany(
                """INSERT OR IGNORE INTO t_campus
                   (campus_id, campus_name, campus_addr, campus_phone, open_time, reg_rule, status, sort_no, create_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                [c + (ts, ts) for c in campuses],
            )

            # 科室 + 医生
            departments, doctors = [], []
            for i, s in enumerate(DEPT_SEED, start=1):
                campus_id, dept_name, intro, dept_type, doc_name, title, skill, fee = s
                dept_id = "D" + _pad(i, 3)
                doctor_id = "YS" + _pad(i, 4)
                departments.append(
                    (dept_id, dept_name, campus_id, None, dept_type, intro, "1", i, ts, ts)
                )
                doctors.append(
                    (
                        doctor_id, doc_name, dept_id, title,
                        "1" if title == "主治医师" else "2",
                        skill, "", "110" + doctor_id[2:], "1", fee, ts, ts,
                    )
                )
            conn.executemany(
                """INSERT OR IGNORE INTO t_department
                   (dept_id, dept_name, campus_id, parent_id, dept_type, dept_intro, dept_status, sort_no, create_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                departments,
            )
            conn.executemany(
                """INSERT OR IGNORE INTO t_doctor
                   (doctor_id, doctor_name, dept_id, title, doctor_level, skill, avatar_url, practice_no, status, fee, create_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                doctors,
            )

            # 排班 + 号源（复刻前端确定性生成规则）
            # 预占号源必须同步生成预约单与支付流水，否则 slot_status='1' 却没有占用者，
            # 与 t_appointment / booked_count 对不上（历史上这个不一致曾被当成 bug）。
            today = date.today()
            schedules, slots, seeded_appts, seeded_pays = [], [], [], []
            for di, s in enumerate(DEPT_SEED):
                campus_id = s[0]
                doctor_id = "YS" + _pad(di + 1, 4)
                dept_id = "D" + _pad(di + 1, 3)
                doctor_level = "1" if s[5] == "主治医师" else "2"
                visit_type = "1" if doctor_level == "1" else "2"
                fee = s[7]
                for day in range(1, 15):
                    if (day + di) % 7 == 0:  # 轮休
                        continue
                    d = today + timedelta(days=day)
                    date_key = d.isoformat()
                    for pi, (period_code, times) in enumerate(PERIODS):
                        if (day + di + pi) % 2 != 0:  # 上午/下午交替
                            continue
                        schedule_id = f"PB{d.strftime('%Y%m%d')}{doctor_id}{period_code}"
                        booked = (day * 3 + di * 2 + pi) % 4
                        remain = 6 - booked
                        schedules.append(
                            (
                                schedule_id, doctor_id, dept_id, campus_id, date_key,
                                period_code, visit_type, f"{chr(65 + pi)}区{100 + di}",
                                6, booked, remain, fee, "3" if remain == 0 else "1",
                                1, ts, ts,
                            )
                        )
                        for slot_no in range(1, 7):
                            occupied = slot_no <= booked
                            slot_id = f"{schedule_id}{_pad(slot_no, 2)}"
                            # 预占号源分配一位演示患者并生成预约单
                            appt_id = None
                            if occupied:
                                patient_id, card_id = SEED_OCCUPANTS[
                                    (di + day + pi + slot_no) % len(SEED_OCCUPANTS)
                                ]
                                appt_id = f"YY{schedule_id[2:]}{_pad(slot_no, 2)}"
                                # pay_status='1'（已支付）：历史占用号源都是已缴费的预约
                                seeded_appts.append((
                                    appt_id, patient_id, card_id, campus_id, dept_id,
                                    doctor_id, schedule_id, slot_id, slot_no,
                                    date_key, period_code, visit_type, "0", ts,
                                    "1", fee, "1", times[(slot_no - 1) % len(times)], ts, ts,
                                ))
                                # 支付渠道：1=微信 2=支付宝，按序号交替分布
                                pay_ch = "1" if (di + slot_no) % 2 == 0 else "2"
                                seeded_pays.append((
                                    f"PAY{appt_id[2:]}", appt_id, patient_id,
                                    "1", pay_ch, fee, 0, f"TRADE{appt_id[2:]}", "1", ts, ts,
                                ))
                            slots.append(
                                (
                                    slot_id, schedule_id, slot_no,
                                    times[(slot_no - 1) % len(times)],
                                    "1" if occupied else "0",
                                    appt_id, ts if occupied else None, ts, ts,
                                )
                            )
            conn.executemany(
                """INSERT OR IGNORE INTO t_schedule
                   (schedule_id, doctor_id, dept_id, campus_id, visit_date, visit_period,
                    visit_type, room_no, total_count, booked_count, remain_count, reg_fee,
                    schedule_status, version, create_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                schedules,
            )

            # 患者（真人 + 历史占用号源的虚拟患者）
            patient_pwd = hash_password(DEMO_PATIENT_PASSWORD)
            patients = [p + ("1",) for p in DEMO_PATIENTS]      # 可登录的演示患者
            patients += [p + ("1",) for p in VIRTUAL_PATIENTS]   # 仅占号用，无账号
            conn.executemany(
                """INSERT OR IGNORE INTO t_patient
                   (patient_id, patient_name, id_card_no, phone, gender,
                    birth_date, patient_status, create_time)
                   VALUES (?,?,?,?,?,?,?,?)""",
                [p + (ts,) for p in patients],
            )

            # 账号：18800006362 属于李媛；身份证唯一
            conn.execute(
                """INSERT OR IGNORE INTO t_account
                   (account_no, id_card_no, pwd_hash, account_status, create_time)
                   VALUES (?,?,?,?,?)""",
                ("18800006362", "33010219900615324X", patient_pwd, "1", ts),
            )
            # 绑定：李媛=本人(默认)，李小宝=家属
            conn.executemany(
                """INSERT OR IGNORE INTO t_account_patient
                   (account_no, patient_id, relation, is_default, bind_time)
                   VALUES (?,?,?,?,?)""",
                [
                    ("18800006362", "P20260001", "1", "1", ts),
                    ("18800006362", "P20260002", "2", "0", ts),
                ],
            )

            # 演示管理员账号
            conn.execute(
                """INSERT OR IGNORE INTO t_admin
                   (admin_id, username, pwd_hash, real_name, role, status, create_time)
                   VALUES (?,?,?,?,?,?,?)""",
                ("A00000001", DEMO_ADMIN_USERNAME, hash_password(DEMO_ADMIN_PASSWORD),
                 "系统管理员", "admin", "1", ts),
            )
            # 就诊卡：一人一张，按新卡号规则生成
            for pid, campus in (("P20260001", "QY01"), ("P20260002", "QY01")):
                ensure_card_for_patient(conn, pid, campus_id=campus)

            # 虚拟患者的就诊卡（固定卡号，供预占号源的预约单引用）
            for pid, card_id in SEED_OCCUPANTS:
                conn.execute(
                    """INSERT OR IGNORE INTO t_patient_card
                       (card_id, card_no, patient_id, card_type, campus_id, balance,
                        card_status, bind_time, create_time)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (card_id, card_id, pid, "1", "QY01", 0, "1", ts, ts),
                )

            # 循环外键处理：t_slot.appointment_id → t_appointment，t_appointment.slot_id → t_slot
            # 因此分两步：先插号源（appointment_id 置空）→ 插预约 → 回填号源 appointment_id。

            # 号源（appointment_id 暂空）
            conn.executemany(
                """INSERT OR IGNORE INTO t_slot
                   (slot_id, schedule_id, slot_no, slot_time, slot_status, appointment_id,
                    lock_time, create_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                [(s[0], s[1], s[2], s[3], s[4], None, s[6], s[7], s[8]) for s in slots],
            )

            # 历史占用号源对应的预约单
            conn.executemany(
                """INSERT OR IGNORE INTO t_appointment
                   (appointment_id, patient_id, card_id, campus_id, dept_id, doctor_id,
                    schedule_id, slot_id, slot_no, visit_date, visit_period, visit_type,
                    appoint_status, appoint_time, channel, reg_fee, pay_status,
                    slot_time, create_time, update_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                seeded_appts,
            )

            # 回填号源的 appointment_id，完成双向关联
            conn.executemany(
                "UPDATE t_slot SET appointment_id=? WHERE slot_id=?",
                [(s[5], s[0]) for s in slots if s[5]],
            )

            conn.executemany(
                """INSERT OR IGNORE INTO t_payment
                   (pay_id, appointment_id, patient_id, pay_type, pay_channel,
                    pay_amount, refund_amount, trade_no, pay_status, pay_time, create_time)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                seeded_pays,
            )
    finally:
        conn.close()

    return {
        "campuses": len(campuses),
        "departments": len(departments),
        "doctors": len(doctors),
        "schedules": len(schedules),
        "slots": len(slots),
        "patients": len(patients),
        "seeded_appointments": len(seeded_appts),
        "seeded_payments": len(seeded_pays),
        "generated_at": ts,
    }


def ensure_admin_account() -> None:
    """兼容已有库：确保演示管理员账号与演示账号/绑定存在（幂等）。

    供 app.py / admin_app.py 的 lifespan 在非空库时调用。
    """
    conn = connect()
    try:
        with transaction(conn):
            ts = now_iso()
            conn.execute(
                """INSERT OR IGNORE INTO t_admin
                   (admin_id, username, pwd_hash, real_name, role, status, create_time)
                   VALUES (?,?,?,?,?,?,?)""",
                ("A00000001", DEMO_ADMIN_USERNAME, hash_password(DEMO_ADMIN_PASSWORD),
                 "系统管理员", "admin", "1", ts),
            )
            conn.execute(
                """INSERT OR IGNORE INTO t_account
                   (account_no, id_card_no, pwd_hash, account_status, create_time)
                   VALUES (?,?,?,?,?)""",
                ("18800006362", "33010219900615324X",
                 hash_password(DEMO_PATIENT_PASSWORD), "1", ts),
            )
            conn.execute(
                """INSERT OR IGNORE INTO t_account_patient
                   (account_no, patient_id, relation, is_default, bind_time)
                   VALUES (?,?,?,?,?)""",
                ("18800006362", "P20260001", "1", "1", ts),
            )
            conn.execute(
                """INSERT OR IGNORE INTO t_account_patient
                   (account_no, patient_id, relation, is_default, bind_time)
                   VALUES (?,?,?,?,?)""",
                ("18800006362", "P20260002", "2", "0", ts),
            )
            for pid, campus in (("P20260001", "QY01"), ("P20260002", "QY01")):
                if conn.execute("SELECT 1 FROM t_patient WHERE patient_id=?", (pid,)).fetchone():
                    ensure_card_for_patient(conn, pid, campus_id=campus)
    finally:
        conn.close()
