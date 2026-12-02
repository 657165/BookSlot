-- 浙大一院预约挂号系统 SQLite DDL
-- 依据《浙大一院预约挂号系统_层次结构图与数据库表结构设计(2).docx》第 3 章 12 张业务表翻译。
-- 类型映射：VARCHAR/CHAR -> TEXT，DATETIME/DATE -> TEXT(ISO)，DECIMAL -> NUMERIC，BIGINT AUTO -> INTEGER AUTOINCREMENT。

PRAGMA foreign_keys = OFF;

-- 1. 院区表
CREATE TABLE IF NOT EXISTS t_campus (
  campus_id     TEXT PRIMARY KEY,
  campus_name   TEXT NOT NULL UNIQUE,
  campus_addr   TEXT,
  campus_phone  TEXT,
  open_time     TEXT,
  reg_rule      TEXT,
  status        TEXT NOT NULL DEFAULT '1',
  sort_no       INTEGER,
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT
);

-- 2. 科室表（按院区组织，parent_id 支持科室树）
CREATE TABLE IF NOT EXISTS t_department (
  dept_id      TEXT PRIMARY KEY,
  dept_name    TEXT NOT NULL,
  campus_id    TEXT NOT NULL REFERENCES t_campus(campus_id),
  parent_id    TEXT REFERENCES t_department(dept_id),
  dept_type    TEXT NOT NULL DEFAULT '1',
  dept_intro   TEXT,
  dept_status  TEXT NOT NULL DEFAULT '1',
  sort_no      INTEGER,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT
);
CREATE INDEX IF NOT EXISTS idx_department_campus ON t_department(campus_id, sort_no);

-- 3. 医生表（fee 为前端种子迁移保留字段；排班以 t_schedule.reg_fee 为准）
CREATE TABLE IF NOT EXISTS t_doctor (
  doctor_id     TEXT PRIMARY KEY,
  doctor_name   TEXT NOT NULL,
  dept_id       TEXT NOT NULL REFERENCES t_department(dept_id),
  title         TEXT,
  doctor_level  TEXT NOT NULL DEFAULT '1',
  skill         TEXT,
  avatar_url    TEXT,
  practice_no   TEXT,
  status        TEXT NOT NULL DEFAULT '1',
  fee           NUMERIC NOT NULL DEFAULT 0,
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT
);
CREATE INDEX IF NOT EXISTS idx_doctor_dept ON t_doctor(dept_id);

-- 4. 医生排班表
-- 文档 UK1 写 visit_date+visit_period，但同一天同一时段会有多名医生出诊，
-- 因此唯一键按业务实际落为 (doctor_id, visit_date, visit_period)。
CREATE TABLE IF NOT EXISTS t_schedule (
  schedule_id      TEXT PRIMARY KEY,
  doctor_id        TEXT NOT NULL REFERENCES t_doctor(doctor_id),
  dept_id          TEXT NOT NULL REFERENCES t_department(dept_id),
  campus_id        TEXT NOT NULL REFERENCES t_campus(campus_id),
  visit_date       TEXT NOT NULL,
  visit_period     TEXT NOT NULL,
  visit_type       TEXT NOT NULL DEFAULT '1',
  room_no          TEXT,
  total_count      INTEGER NOT NULL DEFAULT 0,
  booked_count     INTEGER NOT NULL DEFAULT 0,
  remain_count     INTEGER NOT NULL DEFAULT 0,
  reg_fee          NUMERIC NOT NULL DEFAULT 0,
  schedule_status  TEXT NOT NULL DEFAULT '1',
  version          INTEGER NOT NULL DEFAULT 1,
  create_time      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time      TEXT,
  UNIQUE (doctor_id, visit_date, visit_period)
);
CREATE INDEX IF NOT EXISTS idx_schedule_query ON t_schedule(campus_id, dept_id, doctor_id, visit_date);
CREATE INDEX IF NOT EXISTS idx_schedule_date ON t_schedule(visit_date);

-- 5. 号源明细表
-- appointment_id 为循环外键：t_appointment.slot_id 指向本表，本列回填预约单。
-- version 为「号源级」乐观锁：抢号时校验本号源的版本，避免同一排班下
-- 不同号源互相踩踏（排班级 version 会把并发抢不同号源的请求误判为冲突）。
CREATE TABLE IF NOT EXISTS t_slot (
  slot_id        TEXT PRIMARY KEY,
  schedule_id    TEXT NOT NULL REFERENCES t_schedule(schedule_id),
  slot_no        INTEGER NOT NULL,
  slot_time      TEXT,
  slot_status    TEXT NOT NULL DEFAULT '0',
  version        INTEGER NOT NULL DEFAULT 1,
  appointment_id TEXT REFERENCES t_appointment(appointment_id),
  lock_time      TEXT,
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time    TEXT,
  UNIQUE (schedule_id, slot_no)
);
CREATE INDEX IF NOT EXISTS idx_slot_schedule ON t_slot(schedule_id, slot_status);

-- 6. 患者信息表（自然人：身份证唯一，一人一条）
-- 账号相关字段（account_no / relation / pwd_hash）已剥离到 t_account 与 t_account_patient：
--   relation 描述的是「这个人相对某个账号」的关系，同一人在不同账号下不同，不能存为本体属性。
CREATE TABLE IF NOT EXISTS t_patient (
  patient_id     TEXT PRIMARY KEY,
  patient_name   TEXT NOT NULL,
  id_card_no     TEXT NOT NULL UNIQUE,
  phone          TEXT NOT NULL,
  gender         TEXT,
  birth_date     TEXT,
  patient_status TEXT NOT NULL DEFAULT '1',
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_patient_phone ON t_patient(phone);

-- 6.1 账号表（手机号即账号，登录凭证）
CREATE TABLE IF NOT EXISTS t_account (
  account_no     TEXT PRIMARY KEY,
  id_card_no     TEXT NOT NULL UNIQUE,        -- 一人只能注册一个账号
  pwd_hash       TEXT NOT NULL,
  account_status TEXT NOT NULL DEFAULT '1',   -- 1正常 2冻结
  last_login     TEXT,
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 6.2 账号-就诊人绑定表（一个账号可绑多名就诊人；同一人可被多个账号绑定）
CREATE TABLE IF NOT EXISTS t_account_patient (
  account_no  TEXT NOT NULL REFERENCES t_account(account_no),
  patient_id  TEXT NOT NULL REFERENCES t_patient(patient_id),
  relation    TEXT NOT NULL DEFAULT '2',      -- 1本人 2家属 3朋友
  is_default  TEXT NOT NULL DEFAULT '0',      -- 1=该账号的默认就诊人
  bind_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (account_no, patient_id)
);
CREATE INDEX IF NOT EXISTS idx_ap_patient ON t_account_patient(patient_id);
-- 一个账号最多一个「本人就诊人」（DB 层强约束，防并发重复）
CREATE UNIQUE INDEX IF NOT EXISTS idx_ap_self_unique
  ON t_account_patient(account_no) WHERE relation='1';

-- 7. 就诊卡表（按身份证一人一卡）
CREATE TABLE IF NOT EXISTS t_patient_card (
  card_id      TEXT PRIMARY KEY,
  card_no      TEXT NOT NULL UNIQUE,
  patient_id   TEXT NOT NULL UNIQUE REFERENCES t_patient(patient_id),
  card_type    TEXT NOT NULL DEFAULT '1',
  campus_id    TEXT REFERENCES t_campus(campus_id),
  balance      NUMERIC NOT NULL DEFAULT 0,
  card_status  TEXT NOT NULL DEFAULT '1',
  bind_time    TEXT,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_card_patient ON t_patient_card(patient_id);

-- 8. 预约记录表
-- slot_time / cancel_reason / cancel_time 为前端原型已有字段，保留以平滑迁移。
CREATE TABLE IF NOT EXISTS t_appointment (
  appointment_id  TEXT PRIMARY KEY,
  patient_id      TEXT NOT NULL REFERENCES t_patient(patient_id),
  card_id         TEXT REFERENCES t_patient_card(card_id),
  campus_id       TEXT NOT NULL REFERENCES t_campus(campus_id),
  dept_id         TEXT NOT NULL REFERENCES t_department(dept_id),
  doctor_id       TEXT NOT NULL REFERENCES t_doctor(doctor_id),
  schedule_id     TEXT NOT NULL REFERENCES t_schedule(schedule_id),
  slot_id         TEXT NOT NULL REFERENCES t_slot(slot_id),
  slot_no         INTEGER NOT NULL,
  visit_date      TEXT NOT NULL,
  visit_period    TEXT NOT NULL,
  visit_type      TEXT NOT NULL DEFAULT '1',
  appoint_status  TEXT NOT NULL DEFAULT '0',
  appoint_time    TEXT NOT NULL,
  channel         TEXT NOT NULL DEFAULT '1',
  reg_fee         NUMERIC NOT NULL DEFAULT 0,
  pay_status      TEXT NOT NULL DEFAULT '0',
  slot_time       TEXT,
  cancel_reason   TEXT,
  cancel_time     TEXT,
  create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT
);
CREATE INDEX IF NOT EXISTS idx_appointment_patient ON t_appointment(patient_id, appoint_time DESC);
CREATE INDEX IF NOT EXISTS idx_appointment_schedule ON t_appointment(schedule_id, appoint_status);
CREATE INDEX IF NOT EXISTS idx_appointment_status ON t_appointment(appoint_status, visit_date);

-- 9. 取消预约记录表
CREATE TABLE IF NOT EXISTS t_cancel_record (
  cancel_id      TEXT PRIMARY KEY,
  appointment_id TEXT NOT NULL REFERENCES t_appointment(appointment_id),
  patient_id     TEXT NOT NULL REFERENCES t_patient(patient_id),
  apply_time     TEXT NOT NULL,
  cancel_reason  TEXT,
  cancel_channel TEXT NOT NULL DEFAULT '1',
  check_flag     TEXT NOT NULL DEFAULT '1',
  fail_reason    TEXT,
  cancel_time    TEXT,
  release_flag   TEXT NOT NULL DEFAULT '0',
  refund_flag    TEXT NOT NULL DEFAULT '0',
  operator       TEXT,
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_cancel_appointment ON t_cancel_record(appointment_id);

-- 10. 支付与退费记录表
CREATE TABLE IF NOT EXISTS t_payment (
  pay_id         TEXT PRIMARY KEY,
  appointment_id TEXT NOT NULL REFERENCES t_appointment(appointment_id),
  patient_id     TEXT NOT NULL REFERENCES t_patient(patient_id),
  pay_type       TEXT NOT NULL,
  pay_channel    TEXT NOT NULL DEFAULT '1',
  pay_amount     NUMERIC NOT NULL DEFAULT 0,
  refund_amount  NUMERIC NOT NULL DEFAULT 0,
  trade_no       TEXT UNIQUE,
  pay_status     TEXT NOT NULL DEFAULT '0',
  pay_time       TEXT,
  refund_time    TEXT,
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_payment_appointment ON t_payment(appointment_id);

-- 11. 消息通知表
CREATE TABLE IF NOT EXISTS t_notification (
  msg_id         TEXT PRIMARY KEY,
  patient_id     TEXT NOT NULL REFERENCES t_patient(patient_id),
  appointment_id TEXT REFERENCES t_appointment(appointment_id),
  msg_type       TEXT NOT NULL,
  channel        TEXT NOT NULL DEFAULT '1',
  title          TEXT NOT NULL,
  content        TEXT NOT NULL,
  send_status    TEXT NOT NULL DEFAULT '1',
  send_time      TEXT,
  read_flag      TEXT NOT NULL DEFAULT '0',
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_notification_patient ON t_notification(patient_id, create_time DESC);

-- 12. 操作日志表
CREATE TABLE IF NOT EXISTS t_operation_log (
  log_id         INTEGER PRIMARY KEY AUTOINCREMENT,
  biz_type       TEXT NOT NULL,
  biz_id         TEXT NOT NULL,
  operator_id    TEXT,
  operator_role  TEXT NOT NULL DEFAULT '1',
  operation      TEXT NOT NULL,
  before_status  TEXT,
  after_status   TEXT,
  op_time        TEXT NOT NULL,
  remark         TEXT,
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 13. 管理员账号表（后台管理端鉴权）
CREATE TABLE IF NOT EXISTS t_admin (
  admin_id     TEXT PRIMARY KEY,
  username     TEXT NOT NULL UNIQUE,
  pwd_hash     TEXT NOT NULL,
  real_name    TEXT NOT NULL DEFAULT '系统管理员',
  role         TEXT NOT NULL DEFAULT 'admin',
  status       TEXT NOT NULL DEFAULT '1',
  last_login   TEXT,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_admin_username ON t_admin(username);
CREATE INDEX IF NOT EXISTS idx_log_biz ON t_operation_log(biz_type, biz_id);
