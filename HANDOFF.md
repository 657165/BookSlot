# 浙大一院预约挂号系统 — 结构化交接文档

> 版本: 2.0  
> 更新: 2026-12-02  
> 工作区: `C:\Users\657165\Desktop\软件工程\zju1-appointment`  
> 项目性质: uni-app Vue3 前端原型 + FastAPI/SQLite 真实后端 + 独立后台管理端

---

## 1. 项目概述

本系统是一个**可运行的预约挂号原型**，已实现从"本地假数据"到"真实数据库落库"的完整升级：

| 层 | 技术 | 端口 | 数据源 |
|---|---|---|---|
| 患者端 H5 | uni-app + Vue3 + Vite | 5000 | 通过 REST 调患者端 API |
| 患者端 API | FastAPI + SQLite(WAL) | 8000 | `backend/hospital.db` |
| 后台管理端 | 独立 FastAPI + 静态单页 | 4000 | 与患者端**共用同一 SQLite** |

**不在范围内**：签到就诊/候诊流程（用户明确不做）、支付网关对接、短信网关。

**已实现认证鉴权**：患者端与后台管理端均有独立登录，JWT（Bearer Token）保护全部业务接口，角色隔离。详见第 2.4 / 8.3 节。

---

## 2. 当前完成状态（截至 2026-12-02）

### 2.1 患者端前后端数据连通 ✅

- 前端 `src/utils/db.js` 已从 localStorage 方案重写为**后端数据源**：启动时调 `/bootstrap` 一次拉取 12 张表，原地 `splice` 更新 reactive 数组，11 个业务页面的 computed 无需改动。
- `src/utils/api.js` 封装全部 REST 调用，错误码透传（`SLOT_TAKEN`/`DUPLICATE`/`TIMEOUT` 等）。
- `src/store/index.js` 所有写操作（预约/取消/就诊人/消息）改为 async，走 REST。
- `App.vue` 的 `onLaunch` 调 `store.bootstrap()`；`main.js` 不再同步初始化假数据。
- confirm/appointment-detail/patient-edit/messages/mine 五个交互页面已改 async/await。
- 端到端验证通过：预约 → 重复拦截 → 取消回补 → 号源回退 → 消息/流水/日志落库 → 重置演示数据。

### 2.2 后台管理端（排班维护）✅

- 独立服务 `backend/admin_app.py`，默认端口 4000，`/admin` 托管单页维护 UI。
- 与患者端共用 `backend/hospital.db`，通过 WAL + `BEGIN IMMEDIATE` 串行化写操作。
- 功能：
  - 数据概览（排班/号源/可约/停诊/有效预约计数）
  - 排班查询（院区/科室/医生/状态/日期范围）
  - 批量生成排班（选医生、日期区间、上午/下午、号源数、挂号费、诊室）——**按 schedule_id 幂等跳过已存在**
  - 编辑排班（诊室/挂号费）
  - 停诊/复诊（停诊把可约号源置停用；复诊恢复并自动重算 remain/status）
  - 删除排班（有有效预约则返回 409 拒绝）
  - 号源明细查看、操作日志落 `t_operation_log`（biz_type='05'）
- 端到端验证通过：批量生成 4 排班/16 号源 → 重复生成 skipped=4（幂等）→ 编辑（挂号费 66.5→88.8）→ 停诊（schedule_status='2'）→ 复诊（恢复 '1'）→ 删除，数据库恢复初始 504 排班/3024 号源。

### 2.3 一键启动脚本 ✅（前台显示 + 后台服务）

- `start-dev.bat`：脚本窗口留在**前台**显示启动进度；三个服务用 `Start-Process -WindowStyle Hidden` 在**后台运行**（无服务窗口），日志重定向到 `logs/`。前台每 2 秒轮询一次端口，哪个端口起来就立即打印 `[UP] Port XXXX is listening`，最多等 90 秒（前端首次编译约 40-60 秒）；全部起来后打印访问地址并 `pause` 停留窗口。**刻意不用 `--reload`**：uvicorn reload 会派生 watchdog 子进程，跨会话/后台模式下清理不干净。
- `stop-dev.bat`：按 4000/8000/5000 端口 `taskkill /T /F` 杀整棵进程树；额外扫描并清理历史上由 `--reload` 遗留的孤儿 spawn 子进程（父进程已不存在者），最后复查三端口是否全部释放。
- 日志目录：`zju1-appointment/logs/`（首次启动自动创建）。

### 2.4 认证鉴权（JWT，双角色）✅

- **零依赖实现**：标准库手写 HS256 JWT + PBKDF2-HMAC-SHA256 密码哈希（12 万次迭代），不引入 bcrypt/passlib，规避版本兼容坑。
- **双角色隔离**：患者（`role=patient`）与管理端（`role=admin`）token 互不通用，跨角色访问返回 401。
- **患者端**：登录页 `pages/login/login` + 注册页 `pages/register/register` + 找回密码页 `pages/reset-password/reset-password`；token 存 `uni` storage（key `zju1-token`），`api.js` 自动加 `Authorization: Bearer`，401 时清 token 并跳登录页；`App.vue` 启动先 `initAuth()` 校验会话。
- **管理端**：`/admin` 页面匿名可访问以便显示登录框；`/admin/auth/login`、`/admin/auth/me` 放行，其余 `/admin/*` 业务接口经中间件校验 admin token；token 存 localStorage。
- **演示凭据**：患者 `18800006362` / `123456`；管理员 `admin` / `admin123`；找回密码用手机号+身份证（`330102199006153241`）双因子，无需短信。
- 端到端验证通过 34 项（鉴权 22 + 注册 12）：详见第 10 节。

### 2.5 患者自助注册 ✅

- 接口 `POST /auth/register`：手机号即账号，实名身份证唯一。
- **校验**：手机号正则 `1[3-9]\d{9}`；身份证 15/18 位并校验 GB11643 校验位；自动从身份证解析出生日期与性别。
- **唯一性**：同一手机号仅允许一个「本人」账号（`ACCOUNT_EXISTS`）；身份证全表唯一（`ID_CARD_EXISTS`）。
- **注册即登录**：成功后直接签发 JWT，前端自动进入首页。
- **自动开户**：注册时自动写入 `t_patient_card` 一张普通就诊卡。
- 密码 PBKDF2 哈希存储，不落明文。
- 前端注册页 `pages/register/register`，登录页提供「立即注册 / 找回密码」入口。

### 2.6 多账号数据隔离 ✅

> 修复的缺陷：注册上线后 `/bootstrap` 仍返回全表，导致「就诊人管理」里把不同账号的本人混在一起显示，且能读到他人的预约与消息。

- **`/bootstrap` 按登录账号过滤**（v2 起走 `t_account_patient` 绑定关系）：基础数据公共；就诊人带 `relation`/`is_default`/`card`；卡、预约、取消、支付、通知按账号名下 patient_id 集合；日志按 `operator_id`。
- **接口级越权防护**：
  - `/patients`：只返回当前账号绑定的人；`{id}` 详情/修改校验绑定关系，跨账号 → 403；新增时归属由 token 决定（忽略客户端传值）。
  - 同账号只能有一个「本人」（`SELF_EXISTS` 409），DB 层另有部分唯一索引兜底。
  - `/appointments`：预约、列表、详情、取消均校验 patient 归属，跨账号 → 403。
  - `/notifications`：列表/已读/全部已读均校验归属。
- 验证：`v2_e2e.py` 37 项全 PASS（含跨账号 403、DB 层拒第二本人等）。

### 2.7 数据模型 v2：账号 / 就诊人 / 就诊卡 ✅

> 破坏性重构。起因：「一个账号有多个本人」串显 + `relation` 语义放错表 + 家属无法独立注册。

**新模型**

```
t_account(account_no PK, id_card_no UNIQUE, pwd_hash)     一人一账号（身份证唯一）
t_patient(patient_id PK, id_card_no UNIQUE, ...)          自然人，不含账号信息
t_account_patient(account_no, patient_id, relation, is_default)  绑定关系（多对多）
t_patient_card(patient_id UNIQUE, card_no UNIQUE, ...)    一人一卡
```

**为什么 `relation` 必须搬走**：李小宝在妈妈账号下是「家属」，在自己账号下是「本人」——同一人的 relation 因账号视角而异，不能存为 `t_patient` 本体属性。

**核心规则（已实现）**
- 身份证一人一账号：`t_account.id_card_no UNIQUE`；重复注册 → 409 `ID_CARD_EXISTS`。
- 一人一卡：`t_patient_card.patient_id UNIQUE`；卡号规则 `KA` + 院区(2) + 日期(8) + 流水(6)，如 `KAQY20261202000003`。
- 发卡幂等：已有卡直接绑定返回，无卡才创建（`card_service.ensure_card_for_patient`）。
- **家属可继承**：李小宝被李媛代建过（`P20260002`），本人用自己的手机号注册时复用同一 `patient_id` 与其就诊卡，两个账号各自持有 binding，各自的 relation 独立（李媛视角=家属，自己视角=本人）。
- 一个账号一个「本人」：应用层 409 + DB 层 `UNIQUE INDEX ... WHERE relation='1'` 双保险。
- 新增就诊人：按身份证复用自然人，无卡才发卡，绑定到当前账号。

**迁移**：`backend/migrate_v2.py`（破坏性，自动备份 `hospital.db.premigrate-*`）。含外键处理、按身份证去重、旧 relation → 绑定的转换、一人一卡收敛。命令：`python migrate_v2.py --check` / `python migrate_v2.py`。

**注意**：演示库原有两张卡号 `KA2026110001/2` 未改（迁移保留旧号），新发卡才用新规则。

**迁移踩过的坑（已修复，勿重蹈）**

1. **外键悬空**：SQLite 的 `ALTER TABLE ... RENAME` 会把其他表指向它的外键自动改写成*旧表名*。迁移时若直接 rename 再 drop，`t_appointment.card_id`、`t_cancel_record/t_payment/t_notification.patient_id`、`t_slot.appointment_id` 会残留指向 `t_patient_old` / `t_patient_card_old` / `t_appointment_broken`，导致所有 INSERT 报 `no such table`。修复：迁移时先把所有引用表 DROP，最后按新结构统一重建（见 `migrate_v2.py` 步骤 3 与 8，`fix_fk.py` 为通用修复脚本）。
2. **`t_schedule` 无 `slot_time`**：`/appointments` 列表曾 JOIN `t_schedule` 取 `slot_time` 报 500，实际该字段已冗余在 `t_appointment` 上，去掉 join 即可。
3. **`models.py` 旧模型**：`PatientIn` / `PatientUpdate` 含 `relation`/`account_no`，与 v2 表结构冲突且易误用，已移除；就诊人请求模型统一放在 `routers/patients.py`（`PatientCreateIn`/`PatientUpdateIn`）。
4. **`services.update_patient` 的 `relation`**：会写 `t_patient` 不存在的列，已从 allowed 集合移除，relation 只经绑定表更新。

### 2.8 种子数据一致性 ✅

> 修复的缺陷：种子为让界面"有些号已被约走"，直接给号源写 `slot_status='1'`，却不创建预约单 → **720 个号源显示"已占用"但无占用者**，`booked_count` 与 `t_appointment` 对不上（管理端"有效预约 0"却满屏已占用）。

**修复方式**：种子生成预占号源时同步创建配套数据，使所有数据都能由业务逻辑推导：

| 数据 | 处理 |
|---|---|
| 4 名虚拟患者（赵敏/钱伟/孙芳/李强） | 写入 `t_patient` + 各一张就诊卡；**不建 `t_account`**（代表"其他就诊人"，不可登录） |
| 720 条预约单 | 每条预占号源生成 `t_appointment`（`appoint_status='0'`） |
| 720 条支付流水 | 每条预约生成 `t_payment`（`pay_status='3'` 无需支付） |
| 号源回填 | 插入后 `UPDATE t_slot SET appointment_id=?` 完成双向关联 |

**循环外键处理**：`t_slot.appointment_id` ↔ `t_appointment.slot_id` 互相引用。插入顺序为：号源（appointment_id 留空）→ 预约 → UPDATE 回填；`init_db(force=True)` 的 DROP 阶段也需先 `PRAGMA foreign_keys = OFF`。

**结果**：管理端统计从"有效预约 0"变为 **720**，与 720 个已占用号源、3024 总号源（可约 2304）完全吻合。

### 2.9 真实支付流程（微信 / 支付宝）✅

> 修复的缺陷：原代码在预约时直接写 `pay_status='3'`（无需支付），却又生成一条 25 元的"支付成功"流水——同一预约单两处状态互相矛盾，且前端根本没有支付环节。

**新的预约-支付闭环**

```
提交预约  →  appoint_status='0'（待就诊） + pay_status='0'（待支付）
            锁号成功，不写资金流水
   ↓ 跳转支付页
选择渠道  →  POST /appointments/{id}/pay  {pay_channel: "1"|"2"}
            1=微信  2=支付宝（仅这两种）
   ↓
支付成功  →  pay_status='1'（已支付） + 写入 t_payment（pay_type='1'，真实金额与渠道）
            记录交易号 trade_no，发通知、写日志
```

**支付方式**：仅支持 **微信(1)** 与 **支付宝(2)**，其他渠道返回 400 `BAD_CHANNEL`。

**关键规则**
- 待支付预约**没有**资金流水；只有支付成功才写 `t_payment`
- 重复支付 → 409 `ALREADY_PAID`
- 超时未支付 → `expire_unpaid_appointments(15)` 自动作废并释放号源（写入取消记录）
- 已支付取消 → 生成退费流水，**退费渠道沿用原支付渠道**
- 待支付取消 → 不产生任何退费流水

**前端**
- 新增 `pages/payment/payment.vue`：显示待付金额、微信/支付宝单选、支付成功弹层
- `confirm.vue` 预约成功后跳支付页（不再直接跳成功页）
- `appointments.vue` 待支付订单显示红色「待支付」角标 + 「去支付」入口
- `appointment-detail.vue` 待支付显示红色提示 + 「去支付 ¥xx」按钮；详情接口附带 `payments` 流水

**种子数据**：720 条历史占用号源的预约统一为 `pay_status='1'`（已支付），支付渠道按序号交替分布（微信 486 / 支付宝 234），与流水表一致。

### 2.10 超时未支付自动释放（惰性校验 + 定期兜底）✅

> 修复的缺陷：`expire_unpaid_appointments()` 写了但**没有任何调用方**，等于死代码 —— 未支付的预约会永久占着号源。

**双机制设计**

| 机制 | 触发时机 | 职责 | 精度 |
|---|---|---|---|
| **惰性校验** | 查号源 / 抢号时 | 保证用户视角永远是真实状态 | 毫秒级精确 |
| **定期兜底** | 后台每 60 秒 | 清理无人访问的过期单，物理释放 | ±60 秒 |

核心认知：**"号源能不能约"由惰性校验决定，"数据库状态何时变更"由兜底决定。** 不必也不应追求"刚好 15:00.000 释放"。

**惰性校验的三处接入**
1. `GET /slots` → 查询前先 `expire_unpaid_appointments(schedule_id=...)`，只清理该排班
2. `book_appointment()` → 目标号源被超时预约占用时，当场作废并释放（同一事务内），然后重新读取 version 继续扣减
3. `is_payment_expired(appoint_time)` → 纯函数，`now - appoint_time > 15min`，不依赖任何字段被更新过

**定期兜底**（[app.py](zju1-appointment/backend/app.py)）
```python
async def _expire_loop():
    while True:
        expire_unpaid_appointments(15)   # 全局清理
        await asyncio.sleep(60)
```
在 `lifespan` 中 `asyncio.create_task` 启动，关闭时 `task.cancel()`。

**超时作废的完整动作**（事务内原子完成）
- 预约 `appoint_status` 0→1，`cancel_reason='超时未支付自动取消'`
- 排班 `booked_count-1` / `remain_count+1` / `version+1`，满号则恢复为正常
- 号源 `slot_status='1'→'0'`，清空 `appointment_id` 与 `lock_time`
- 写 `t_cancel_record`（operator=`system`，release_flag=1，refund_flag=0）
- 写操作日志（biz_type='03'）

**验证**：`expire_e2e.py` 22 项全 PASS，覆盖纯函数判断、惰性清理、全局兜底、未超时不误杀、抢号时惰性释放后被他人成功抢到；后台任务实测日志 `[expire] 已释放 1 个超时未支付预约的号源`。

### 2.11 并发抢号：号源级乐观锁 ✅

> 压测发现的问题：乐观锁原本锁在**排班级**（`t_schedule.version`），导致同一排班下**不同号源互相踩踏**——5 个人抢 5 个不同号源，只有 1 人成功，其余 4 人被误判为 `SLOT_TAKEN`。虽无超卖（安全），但体验不可接受。

**修复**：把乐观锁下沉到**号源级**。

| 层 | 原方案 | 新方案 |
|---|---|---|
| 锁粒度 | `t_schedule.version`（一个排班一把锁） | `t_slot.version`（一个号源一把锁） |
| 扣减顺序 | 先排班后号源 | **先号源**（含 version 校验）后排班 |
| 排班汇总 | 参与 version 校验 | 改为原子 `booked_count+1 / remain_count-1`，不再卡 version |

**关键 SQL**

```sql
-- 1. 号源条件更新：版本不符或已占用都会 rowcount=0
UPDATE t_slot SET slot_status='1', version=version+1, lock_time=?, update_time=?
WHERE slot_id=? AND slot_status='0' AND version=?;

-- 2. 排班汇总原子自增（不参与并发校验）
UPDATE t_schedule
SET booked_count=booked_count+1, remain_count=remain_count-1, version=version+1
WHERE schedule_id=? AND remain_count>0;
```

号源释放（取消 / 超时作废）同样 `version=version+1`，保持语义一致。

**接口变更**：`BookIn.slot_version`（号源级，推荐）；`BookIn.version`（排班级）降级为可选兼容字段。前端 `schedule.vue` 记录 `flow.slotVersion = slot.version`，`store` 提交时传 `slot_version`。

**压测结果对比**

| 场景 | 修复前 | 修复后 |
|---|---|---|
| 20 个不同就诊人抢**同一号源** | 1 成功 / 19 拒绝 | **1 成功 / 19 拒绝**（无超卖，不变） |
| 5 个不同就诊人抢**同排班 5 个不同号源** | **1 成功 / 4 误拒** | **5 成功 / 0 失败** ✅ |
| 号源上的有效预约数 | 1（正确） | 1（正确） |

### 2.12 支付超时校验与页面状态刷新 ✅

> 修复的三个缺陷：
> 1. **`pay_appointment` 不校验 15 分钟时限** —— 只检查"就诊日 00:00"，超时单在兜底任务未跑时仍可支付成功
> 2. **16 个页面都没有 `onShow`** —— 「我的预约」重新展示时不刷新，后台已释放的号源仍显示"待就诊"
> 3. **错误文案错误** —— 超时说成"已过就诊时间"

**① 后端：双时限校验**

```python
# 时限一：下单后 15 分钟内（与兜底清理口径一致）
if is_payment_expired(a["appoint_time"]):
    raise BizError("PAY_TIMEOUT", "支付超时（超过 15 分钟），号源已释放，请重新预约")
# 时限二：不得晚于就诊日 00:00
deadline = datetime.fromisoformat(a["visit_date"] + "T00:00:00")
if datetime.now() >= deadline:
    raise BizError("TIMEOUT", "已过就诊时间，无法支付")
```

`PAY_TIMEOUT` 映射为 409。

**② 前端：`onShow` 静默刷新**

`store` 新增 `refresh()`（失败不打扰用户，静默保留旧数据），接入三个关键页面：

| 页面 | 行为 |
|---|---|
| `appointments.vue` | 每次展示拉最新，别人的取消/后台释放/支付结果都能反映 |
| `appointment-detail.vue` | 同上 |
| `payment.vue` | 同 + 每秒 tick 检查超时 |

**③ 支付页倒计时 + 超时弹层**

- 基于 `appoint_time + 15min` 计算剩余时间，每秒刷新 `剩余 14:32`
- 剩余 ≤ 0 或后端已作废 → 按钮禁用、显示"支付已超时，号源已释放"
- 弹层提供「重新预约」入口
- 支付返回 `PAY_TIMEOUT` / `TIMEOUT` / `STATUS` 时也弹超时提示（而非泛化"支付失败"）

**验证**：`pay_timeout_e2e.py` 10 项全 PASS —— 超时支付返回 `PAY_TIMEOUT` 且不生成流水、14 分钟边界内可付、就诊日已过返回 `TIMEOUT`。

**顺带修的测试缺陷**：多个测试脚本硬编码日期 `2026-12-03` 或选"当天"排班，跨过午夜后必然失败。已改为动态取「就诊日晚于今天」的排班，并从测试患者已有预约中排除，避免互相污染。

**④ 预约详情页也显示倒计时**

原先只有支付页有倒计时，详情页仅显示"待支付"文字。现已补齐（`appointment-detail.vue`）：

- 新增「剩余支付时间」行，`mm:ss` 每秒刷新，剩余 ≤0 显示灰字「已超时」
- 提示条动态显示「请在 <countdown> 内完成缴费」，超时切换为「支付已超时，号源将被自动释放」
- 超时瞬间自动调 `store.refresh()` 同步后端真实状态（可能已被兜底任务作废）
- `onHide` / `onUnload` 清理定时器，避免内存泄漏

验证：`countdown_logic_test.py` 8 项边界全 PASS（刚下单 14:59、5 分钟后 09:59、剩 30 秒、超时 1 秒即 expired、已支付不算超时、后端已作废视为超时、非法时间不崩溃）；真实数据实测 13 分钟前下单剩余 `01:59`。

---

## 3. 技术架构

```
                  ┌──────────────────────────┐
   浏览器 :5000   │ uni-app H5 (Vue3)        │
                  │ src/utils/api.js → HTTP  │
                  └───────────┬──────────────┘
                              │ REST 127.0.0.1:8000
                  ┌───────────▼──────────────┐
                  │ FastAPI 患者端 app.py    │
                  │ routers/* + services.py  │
                  └───────────┬──────────────┘
                              │ sqlite3 (WAL)
   浏览器 :4000   ┌───────────▼──────────────┐
   /admin         │ FastAPI 管理端 admin_app │
                  │ admin/index.html         │
                  └───────────┬──────────────┘
                              │ 同一 SQLite
                  ┌───────────▼──────────────┐
                  │ backend/hospital.db      │
                  │ 12 张业务表              │
                  └──────────────────────────┘
```

**并发安全**：两个进程共用同一 DB，SQLite WAL 模式 + `BEGIN IMMEDIATE` 事务保证写串行化；乐观锁（`t_schedule.version`）防超卖。

---

## 4. 目录结构

```
zju1-appointment/
├── HANDOFF.md                    ← 本文档
├── start-dev.bat                 ← 一键启动（前台显示进度，服务后台运行；4000/8000/5000）
├── stop-dev.bat                  ← 一键停止
├── logs/                         ← 后台服务日志（运行时生成；建议加入 .gitignore）
├── src/
│   ├── App.vue                   ← onLaunch 调 store.bootstrap()
│   ├── main.js
│   ├── manifest.json             ← h5.devServer.port = 5000
│   ├── utils/
│   │   ├── api.js                ← 所有 REST 调用，BASE_URL=/api（Vite 代理同域转发）
│   │   └── db.js                 ← reactive 内存库，loadFromBackend() 拉全量
│   ├── store/index.js            ← async 业务事务
│   └── pages/                    ← 13 个页面（computed 读 db().t_xxx）
├── backend/
│   ├── app.py                    ← 患者端 FastAPI（8000）
│   ├── admin_app.py              ← 管理端 FastAPI（4000）
│   ├── admin/index.html          ← 排班维护单页 UI
│   ├── schema.sql                ← 12 张表 DDL
│   ├── database.py               ← 连接/WAL/事务工具
│   ├── seed.py                   ← 演示数据种子
│   ├── services.py               ← 核心业务事务（乐观锁/取消回补）
│   ├── models.py                 ← Pydantic 请求体
│   ├── routers/                  ← catalog/schedules/appointments/patients/messages/bootstrap
│   ├── requirements.txt          ← fastapi/uvicorn/pydantic
│   ├── smoke_test.py             ← 后端自检脚本
│   ├── .venv/                    ← Python 虚拟环境
│   └── hospital.db               ← SQLite 数据库（运行时生成）
└── README.md
```

---

## 5. 环境常量

| 项 | 路径 |
|---|---|
| Node | `C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe` |
| PNPM | `C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs` |
| Python venv | `C:\Users\657165\Desktop\软件工程\zju1-appointment\backend\.venv\Scripts\python.exe` |
| 数据库 | `C:\Users\657165\Desktop\软件工程\zju1-appointment\backend\hospital.db` |

---

## 6. 启动与停止

### 一键（推荐）

双击 `start-dev.bat` → 脚本窗口停在**前台**实时显示进度，服务在**后台运行**：

```
Starting services in background (no service windows)...
  Admin    :4000  starting...
  API      :8000  starting...
  Frontend :5000  starting... (first compile ~40-60s)

Waiting for ports to come up (max 90s):
  [UP]   Port 4000 is listening
  [UP]   Port 8000 is listening
  [UP]   Port 5000 is listening

All 3 ports are up.
```

| 服务 | 地址 | 日志文件 |
|---|---|---|
| 后台管理端 | http://127.0.0.1:4000/admin | `logs/admin.log` / `logs/admin.err.log` |
| 患者端 API | http://127.0.0.1:8000/docs | `logs/api.log` / `logs/api.err.log` |
| 患者端 H5 | http://localhost:5000/ | `logs/frontend.log` / `logs/frontend.err.log` |

停止：双击 `stop-dev.bat`。

### 手动

```bat
cd /d C:\Users\657165\Desktop\软件工程\zju1-appointment
set PY=C:\Users\657165\Desktop\软件工程\zju1-appointment\backend\.venv\Scripts\python.exe

rem 管理端 4000
start "Admin-4000" cmd /k ""%PY%" -m uvicorn admin_app:app --reload --app-dir backend --port 4000"
rem 患者端 API 8000
start "API-8000" cmd /k ""%PY%" -m uvicorn app:app --reload --app-dir backend --port 8000"
rem 前端 H5 5000
start "Frontend-5000" cmd /k ""C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe" "C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs" run dev:h5"
```

---

## 7. 数据库表（12 张）

| 表 | 说明 |
|---|---|
| `t_campus` | 院区（庆春/总部一期·余杭/之江） |
| `t_department` | 科室（3 院区 × 14 科室） |
| `t_doctor` | 医生 |
| `t_schedule` | 医生排班（含 version 乐观锁） |
| `t_slot` | 号源明细（0可约/1已占用/2已释放） |
| `t_patient` | 就诊人 |
| `t_patient_card` | 就诊卡 |
| `t_appointment` | 预约记录（0待就诊/1已取消/2已过期/3已冻结） |
| `t_cancel_record` | 取消记录 |
| `t_payment` | 支付/退费流水 |
| `t_notification` | 消息通知 |
| `t_operation_log` | 操作日志（只追加） |
| `t_admin` | 管理员账号（认证鉴权新增） |
| `t_account` | 患者账号（手机号主键，身份证唯一 → 一人一号）**v2 新增** |
| `t_account_patient` | 账号-就诊人绑定（承载 relation / is_default）**v2 新增** |

> **v2 数据模型变更（破坏性）**：`t_patient` 已剥离 `account_no` / `relation` / `pwd_hash`，只存自然人（身份证唯一）；账号独立为 `t_account`；关系搬到 `t_account_patient`；`t_patient_card.patient_id` 加唯一约束实现「一人一卡」。

---

## 8. API 契约

### 8.1 患者端（8000）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/bootstrap` | 一次返回全部 12 表 + currentPatientId |
| GET | `/health` | 健康检查 + 表计数 |
| GET | `/campuses` `/departments` `/doctors` | 院区/科室/医生 |
| GET | `/schedules` `/slots` | 排班/号源查询 |
| POST | `/appointments` | 预约（乐观锁防超卖，返回待支付单） |
| POST | `/appointments/{id}/pay` | 支付挂号费（`pay_channel`：1=微信 2=支付宝） |
| POST | `/appointments/{id}/cancel` | 取消预约（已支付则生成退费流水） |
| GET/POST/PUT | `/patients` | 就诊人管理 |
| GET/POST | `/notifications` | 消息通知 |
| POST | `/reset-demo` | 重置演示数据 |

### 8.2 管理端（4000）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin` | 排班维护单页（匿名可访问，显示登录框） |
| POST | `/admin/auth/login` | 管理员登录（放行） |
| GET | `/admin/auth/me` | 当前管理员信息 |
| GET | `/admin/catalog` | 院区/科室/医生下拉数据 |
| GET | `/admin/stats` | 数据概览 |
| GET | `/admin/schedules` | 排班查询（多条件过滤） |
| GET | `/admin/schedules/{id}/slots` | 号源明细 |
| POST | `/admin/schedules/batch` | 批量生成排班（幂等） |
| PUT | `/admin/schedules/{id}` | 编辑排班 |
| PATCH | `/admin/schedules/{id}/status` | 停诊/复诊 |
| DELETE | `/admin/schedules/{id}` | 删除排班（有预约则 409） |

> 除 `/admin` 页面与 `/admin/auth/*` 外，所有 `/admin/*` 接口须带 `Authorization: Bearer <admin token>`。

### 8.3 认证（8000）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 患者注册（手机号+身份证实名，注册即登录） |
| POST | `/auth/login` | 患者登录（`account_no` + `password`） |
| GET | `/auth/me` | 当前患者信息 |
| POST | `/auth/change-password` | 修改密码（需旧密码） |
| POST | `/auth/reset-password` | 找回密码（手机号 + 身份证双因子） |
| POST | `/auth/logout` | 退出登录（前端清 token） |

> 除 `/auth/*` 外，患者端所有接口须带 `Authorization: Bearer <patient token>`；token 载荷含 `role`，患者/管理员 token 跨角色访问返回 401。JWT 密钥环境变量 `ZJU1_JWT_SECRET`，TTL 环境变量 `ZJU1_TOKEN_TTL`（默认 7 天）。

---

## 9. 关键业务逻辑

### 9.1 预约（号源级乐观锁防超卖）

```sql
-- 号源级：只锁这一个号源，同排班其他号源不受影响
UPDATE t_slot
SET slot_status='1', version=version+1, lock_time=?, update_time=?
WHERE slot_id=? AND slot_status='0' AND version=?;

-- 排班汇总：原子自增，不参与并发校验
UPDATE t_schedule
SET booked_count=booked_count+1, remain_count=remain_count-1, version=version+1
WHERE schedule_id=? AND remain_count>0;
```

两条 UPDATE 影响行数都必须为 1，否则事务回滚，前端提示"号源被抢占"。

另有一层 `BEGIN IMMEDIATE` 写锁串行化 SQLite 写入，共三道防线。

### 9.2 取消预约

状态 0→1，号源回补（booked-1/remain+1/version+1），slot 恢复可约，写取消记录 + 退费流水 + 日志 + 通知。超过就诊日 00:00 不可取消。

### 9.3 管理端批量生成

按 `PB{YYYYMMDD}{doctor_id}{period}` 生成 schedule_id，已存在则跳过（幂等）。每个排班按 `total_count` 生成对应号源，时段按 A/P 各 6 个半小时循环。

### 9.4 停诊/复诊

- 停诊（status='2'）：可约 slot → '2'（已释放），schedule_status='2'。
- 复诊（status='1'）：slot '2'→'0'，按可约数重算 remain_count 与 schedule_status（0→'3'已满，>0→'1'正常）。

---

## 10. 验证记录

| 验证项 | 结果 |
|---|---|
| 后端 smoke_test.py | SMOKE TEST PASSED（3院区/42科室/42医生/504排班/3024号源） |
| build:h5 | 通过，无警告 |
| 预约→重复拦截→取消回补→重置 | 全链路 HTTP 验证通过 |
| 管理端批量生成（4排班/16号源，YS0001 12-20~12-21） | created=4 slots=16 skipped=0 ✅ |
| 管理端重复生成 | created=0 skipped=4（幂等）✅ |
| 管理端编辑（挂号费 66.5→88.8）/停诊/复诊/删除 | 全部符合预期，数据库恢复初始 504/3024 ✅ |
| start-dev.bat 端口预检 | 8000/5000 占用时正确输出占用提示并 EXIT=1 ✅ |
| stop-dev.bat + 4000 端口 | 清理后 4000 端口 free ✅ |
| 前台显示 + 后台服务启动 | 实测三端口逐个报 `[UP]`、全部 up 后打印地址、`pause` 停留窗口；服务后台运行无窗口 ✅ |
| 脚本 bug 检查与修复 | 发现 stop 脚本杀不掉 uvicorn --reload 子进程；改为 start 去 --reload + stop 用 /T /F 杀进程树 + 清理孤儿 spawn，实测 start→stop 三端口全部释放 ✅ |
| Vite 代理同域（模拟生产） | `BASE_URL='/api'` + `vite.config.js` proxy `/api`→8000；实测 `http://localhost:5000/api/bootstrap` 与 `/api/health` 均 HTTP 200（3院区/42科室/512排班）✅ |
| 鉴权端到端 `auth_e2e.py` | 22 项全 PASS：未登录401/错密码401/正确登录/打码/带token访问/角色隔离/篡改token/改密码旧失效新生效/找回密码/管理端未登录401/管理员登录/带token访问/患者token跨角色401/管理页匿名可访问 ✅ |
| 鉴权真实 HTTP（Vite代理） | 未登录 `/api/bootstrap`→401、患者登录→200(打码 188****6362)、带token→200、错密码→401、管理端未登录→401、管理员登录→200、带token stats→200、患者token访问管理端→401、管理页匿名→200含登录框、伪造token→401 ✅ |
| 前端 build:h5（含登录页） | 通过（Compiler 5.37 vue3），登录页/找回密码页正确编译 ✅ |
| 注册端到端 `register_e2e.py` | 12 项全 PASS：注册成功/返回token/解析生日性别/注册后登录/带token访问/重复手机号409/重复身份证409/非法手机号400 BAD_PHONE/非法身份证400 BAD_ID_CARD/实名落库/密码哈希/自动发卡 ✅ |
| 注册真实 HTTP（Vite代理） | 注册200并返回打码账号、注册后可直接登录、注册token访问 `/bootstrap` 200、重复手机号409、非法手机号400 ✅ |
| 数据隔离 `isolation_e2e.py` | 22 项全 PASS：A/B 账号各自只看到自己的就诊人、跨账号读改就诊人 403、伪造 account_no 忽略、跨账号挂号/取消/查详情 403、看不到他人预约与消息 ✅ |
| **v2 模型端到端 `v2_e2e.py`** | **37 项全 PASS**：账号/绑定/一人一卡、卡号格式、家属注册继承同人同卡、身份证一人一号、重复手机号/身份证 409、新增复用卡、DB 层拒第二本人、跨账号 403、找回密码 ✅ |
| **v2 迁移 `migrate_v2.py`** | 旧库 2 患者/2 卡 → 新模型：1 账号 / 2 自然人 / 2 绑定 / 2 卡，外键检查无异常 ✅ |
| **smoke_test（v2 重写）** | PASS：种子计数、t_patient 无账号列、一人一卡唯一约束、乐观锁预约、重复/旧版本拦截、取消回补 ✅ |
| **破坏性更新后两端 bug 排查 `bugcheck_v2.py`** | **28 项全 PASS**：预约全链路（创建/列表/详情/取消）、就诊人增改与默认切换、消息已读、管理端 catalog/stats/排班 ✅ |
| 全库外键完整性 | 无悬空外键、`PRAGMA foreign_key_check` 无异常 ✅ |
| **种子数据一致性（三表对齐）** | 720 个预占号源 ↔ 720 条预约单 ↔ 720 条支付流水，`booked_count` 与预约表 100% 吻合，`slot.appointment_id` 无空值 ✅ |
| **支付流程 `payment_e2e.py`** | **23 项全 PASS**：预约后待支付、待支付无流水、微信/支付宝支付成功、重复支付 409、非法渠道 400、已支付取消退费且渠道沿用、待支付取消不退费 ✅ |
| **超时释放 `expire_e2e.py`** | **22 项全 PASS**：纯函数判定、惰性清理单排班、全局兜底、未超时不误杀、抢号惰性释放后被他人抢到；后台任务实测释放成功 ✅ |
| **并发抢号 `concurrency_pure_test.py`** | **PASS**：20 个不同就诊人并发抢同一号源 → 1 成功 19 个 `SLOT_TAKEN`，号源仅 1 条有效预约（**无超卖**）✅ |
| **并发不同号源 `concurrency_multislot_test.py`** | **PASS**：5 人同时抢同排班 5 个不同号源 → **5/5 全成功**（号源级乐观锁无误伤）✅ |
| **支付超时 `pay_timeout_e2e.py`** | **10 项全 PASS**：超时支付返回 `PAY_TIMEOUT` 且不生成流水、14 分钟边界内可支付、就诊日已过返回 `TIMEOUT` ✅ |
| **倒计时逻辑 `countdown_logic_test.py`** | **8 项全 PASS**：14:59 / 09:59 / 剩 30 秒 / 超时 1 秒 expired / 已支付不算超时 / 后端作废视为超时 / 非法时间不崩溃 ✅ |
| 隔离真实 HTTP 复核 | 演示账号登录后 `/bootstrap` 与 `/patients` 只返回本账号 2 名就诊人（本人+家属），预约/消息/流水 0 条他人数据 ✅ |

---

## 11. 已知问题 / 注意事项

1. **沙箱环境端口清理**：DSH 沙箱内部分进程受隔离保护，`taskkill` 可能报"进程未找到"但端口仍 LISTENING；用户桌面双击 bat 无此问题。
2. **前端 API 走 Vite 代理（模拟生产同域）**：`src/utils/api.js` 中 `BASE_URL='/api'`，`vite.config.js` 把 `/api/**` 转发到后端 8000 并去掉 `/api` 前缀；浏览器只见同源请求，CORS 不发生。仅 dev/preview 生效；若纯静态部署（无 Vite）需改回绝对地址或用真实反代。
3. **JWT 密钥与密码**：默认密钥 `zju1-appointment-demo-secret-change-me`、演示密码写在 `seed.py`，仅用于本地演示；真实部署须改 `ZJU1_JWT_SECRET` 环境变量并重置密码。
4. **管理端与患者端共用 DB**：两进程同时写依赖 SQLite WAL + `BEGIN IMMEDIATE`，已验证串行化正常。
5. **签到就诊流程**：用户明确不做，未纳入范围。
6. **测试依赖**：`auth_e2e.py` 用 `fastapi.testclient`，需要 `httpx`（已装入 venv，见 `requirements-dev.txt`）。

---

## 12. 待办与优先级

| 优先级 | 事项 | 状态 |
|---|---|---|
| P0 | 前后端数据连通 | ✅ 完成 |
| P0 | 后台管理端（排班维护，4000） | ✅ 完成 |
| P0 | 结构化交接文档 | ✅ 完成 |
| P1 | 登录鉴权（JWT） | ✅ 完成 |
| P1 | 患者自助注册 | ✅ 完成 |
| P1 | 多账号数据隔离（就诊人/预约/消息归属校验） | ✅ 完成 |
| P0 | 数据模型 v2（账号/绑定/一人一卡 + 迁移） | ✅ 完成 |
| P1 | 患者端微信小程序适配（`dev:mp-weixin`） | 未做 |
| P2 | 部署文档（Nginx 反向代理 + systemd） | 未做 |
| P2 | pytest 单元测试扩充 | 未做 |

---

## 13. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-02 | 初始版本：前端原型识别 + FastAPI/SQLite 后端骨架 + venv |
| 2026-12-02 | 前后端数据连通完成（bootstrap 聚合 + api.js + store async） |
| 2026-12-02 | 后台管理端完成（admin_app.py + admin/index.html，端口 4000） |
| 2026-12-02 | 一键脚本纳入 4000 端口 + 本交接文档 |
| 2026-12-02 | 认证鉴权完成（零依赖 JWT + PBKDF2、患者/管理员双角色、登录页/找回密码、token 拦截、22 项端到端验证） |
| 2026-12-02 | 患者自助注册完成（/auth/register、身份证 GB11643 校验、注册即登录、自动发就诊卡、12 项端到端验证） |
| 2026-12-02 | 修复多账号数据串显：/bootstrap 与 patients/appointments/messages 全部按账号归属过滤，新增 22 项隔离验证 |
| 2026-12-02 | **数据模型 v2（破坏性）**：拆出 t_account / t_account_patient，t_patient 只存自然人，一人一卡，卡号规则化；迁移脚本 + 37 项端到端验证 |
| 2026-12-02 | **修复 v2 遗留缺陷**：外键悬空（rename 致引用表指向旧表）、/appointments 误取 s.slot_time 报 500、models.py 旧模型冲突、update_patient 写 relation；新增 bugcheck_v2.py 28 项两端排查 |
| 2026-12-02 | **修复种子数据一致性**：预占号源同步生成 720 预约单 + 720 支付流水 + 4 名虚拟患者，三表对齐；管理端有效预约 0 → 720 |
| 2026-12-02 | **新增真实支付流程**：预约转待支付 → 支付页选微信/支付宝 → 支付成功才写流水；超时未支付自动释放号源；23 项支付端到端验证 |
| 2026-12-02 | **实现超时释放双机制**：惰性校验（/slots 与抢号时）+ 后台 60 秒兜底循环；修复原函数无调用方的死代码问题，22 项验证 |
| 2026-12-02 | **乐观锁下沉到号源级**：`t_slot` 加 version，修复同排班不同号源互相踩踏（5 连发从 1/5 → 5/5），并发压测验证无超卖 |
| 2026-12-03 | **支付超时双校验 + 页面刷新**：`pay_appointment` 增加 15 分钟校验（`PAY_TIMEOUT`）、支付页倒计时与超时弹层、三个关键页面接 `onShow` 静默刷新；修复测试硬编码日期问题 |

---

**一句话交接**：双击 `start-dev.bat` 启动三端，管理端在 `http://127.0.0.1:4000/admin` 维护排班，患者端在 `http://localhost:5000/` 预约，所有数据落地 `backend/hospital.db`。
