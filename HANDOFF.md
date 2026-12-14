# BookSlot — 浙大一院预约挂号系统 · 结构化交接文档

> 版本: 3.1
> 更新: 2026-12-14
> 项目根目录：本仓库根（下文用 `<repo>` 表示，脚本内一律用 `%~dp0` 相对定位）
> 项目性质: uni-app Vue3 患者端 + FastAPI/SQLite 后端 + 独立后台管理端（课程作业级可运行原型）

---

## 0. 快速上手（3 分钟）

### 前置依赖（需已安装并加入 PATH）

| 依赖 | 版本要求 | 安装方式 |
|---|---|---|
| Node.js | 18+ | https://nodejs.org/ |
| pnpm | 10+ | `npm i -g pnpm` |
| Python | 3.10+ | https://www.python.org/ |

> 项目**不使用任何绝对路径**，三个依赖全部走系统 PATH，换机器无需改配置。

### 启动

进入仓库根目录后执行：

```bat
start-dev.bat
```

**首次运行会自动完成初始化**（无需手动操作）：

1. 检测 `node_modules`，缺失则 `pnpm install`
2. 检测 `backend\.venv`，缺失则 `python -m venv` + `pip install -r requirements.txt`
3. 启动三端并逐端口检测

| 端 | 地址 | 演示账号 |
|---|---|---|
| 患者端 H5 | http://localhost:5000/ | `18800006362` / `123456` |
| 患者端 API 文档 | http://127.0.0.1:8000/docs | — |
| 后台管理端 | http://127.0.0.1:4000/admin | `admin` / `admin123` |

**三个端口均监听 `0.0.0.0`**，局域网内其他设备可用本机 IP 访问：

```powershell
# 查本机局域网 IP
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' }
```

假设本机 IP 为 `192.168.x.x`，则：

| 端 | 局域网地址 |
|---|---|
| 患者端 H5 | `http://192.168.x.x:5000/` |
| 患者端 API 文档 | `http://192.168.x.x:8000/docs` |
| 后台管理端 | `http://192.168.x.x:4000/admin` |

> 前端请求走相对 `/api`，由 Vite 代理转发，因此用 IP 访问时**无需改任何前端配置**。
> ⚠️ 暴露到局域网后请先阅读 [13.2 监听 0.0.0.0 的安全影响](#132-监听-0000-的安全影响)。

停止：`stop-dev.bat`

**若数据库排班过期**（种子只生成未来 14 天，跨天或久置后会过期）：

```powershell
cd backend
& ".\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'.'); from database import init_db; from seed import seed_database; init_db(force=True); print(seed_database(reset=True))"
```

---

## 1. 项目概述

本系统是一个**可运行的预约挂号系统**，覆盖「号源查询 → 预约挂号 → 在线支付 → 取消退费」完整闭环，数据真实落库。

| 层 | 技术 | 端口 | 数据源 |
|---|---|---|---|
| 患者端 H5 | uni-app + Vue3 + Vite | 5000 | 经 Vite 代理调患者端 API |
| 患者端 API | FastAPI + SQLite(WAL) | 8000 | `backend/hospital.db` |
| 后台管理端 | 独立 FastAPI + 静态单页 | 4000 | 与患者端**共用同一 SQLite** |

**不在范围内**：签到就诊 / 候诊叫号（用户明确不做）、真实支付网关对接（微信/支付宝为模拟）、短信网关。

**已实现**：JWT 双角色认证、患者自助注册、多账号数据隔离、一人一卡、真实支付流程（微信/支付宝）、支付超时自动释放、号源级并发控制、后台排班维护。

---

## 2. 技术架构

```
                     ┌────────────────────────────────┐
   浏览器 :5000      │  uni-app H5 (Vue3 + Vite)      │
   /api/** 同源      │  utils/api.js → /api (proxy)   │
                     │  utils/db.js → reactive 缓存   │
                     │  store/index.js → async 事务   │
                     └──────────────┬─────────────────┘
                                    │ Vite proxy: /api → :8000（去前缀）
                     ┌──────────────▼─────────────────┐
                     │  FastAPI 患者端 app.py         │
                     │  routers/{auth,catalog,schedules│
                     │         ,appointments,patients, │
                     │         messages,bootstrap}     │
                     │  services.py / account_service  │
                     │  card_service.py / auth.py      │
                     │  ↳ 启动时 asyncio 后台清理任务  │
                     └──────────────┬─────────────────┘
                                    │ sqlite3 (WAL + BEGIN IMMEDIATE)
   浏览器 :4000      ┌──────────────▼─────────────────┐
   /admin           │  FastAPI 管理端 admin_app.py    │
                     │  admin/index.html（单页 UI）    │
                     │  ↳ 鉴权中间件保护 /admin/* API  │
                     └──────────────┬─────────────────┘
                                    │ 同一 SQLite 文件
                     ┌──────────────▼─────────────────┐
                     │  backend/hospital.db            │
                     │  15 张表                        │
                     └────────────────────────────────┘
```

**并发安全三道防线**

1. `BEGIN IMMEDIATE` 事务：SQLite 写锁串行化
2. `t_slot.version` 号源级乐观锁：同号源严格串行，不同号源互不影响
3. 条件更新 `WHERE slot_status='0'`：即使版本判断被绕过也不会重复占用

### 2.1 运行时依赖（全部走系统 PATH）

| 依赖 | 版本 | 用途 |
|---|---|---|
| Node.js | 18+ | Vite / uni-app 构建 |
| pnpm | 10+ | 前端依赖管理 |
| Python | 3.10+ | FastAPI 后端 |

**不写任何绝对路径**：脚本用 `%~dp0`、Python 测试用 `__file__` 定位自身。

### 2.2 pnpm 配置要点

`pnpm-workspace.yaml` 是当前生效的配置载体：

```yaml
packages:
  - '.'

allowBuilds:          # pnpm 11 的有效键名（onlyBuiltDependencies 已失效）
  core-js: true
  core-js-pure: true
  esbuild: true

verifyDepsBeforeRun: false
```

> `package.json` 里的 `pnpm` 字段在 pnpm 11 下**完全不读**，配置必须写在 `pnpm-workspace.yaml`。详见 13.4。

---

## 3. 目录结构

```
BookSlot/
├── HANDOFF.md                    ← 本文档
├── README.md                     ← 面向使用者的简要说明
├── start-dev.bat                 ← 一键启动（前台显示进度，服务后台运行）
├── stop-dev.bat                  ← 一键停止（按端口杀进程树）
├── vite.config.js                ← /api 代理到 8000（模拟生产同域，无 CORS）
├── package.json / pnpm-lock.yaml
├── index.html
├── logs/                         ← 运行时日志（已 gitignore）
├── src/
│   ├── App.vue                   ← onLaunch → store.initAuth()
│   ├── main.js
│   ├── pages.json                ← 17 个页面路由
│   ├── manifest.json             ← h5.devServer.port = 5000
│   ├── utils/
│   │   ├── api.js                ← REST 封装，自动带 Bearer，401 清 token 跳登录
│   │   ├── auth-store.js         ← 401 回调桥接（避免循环依赖）
│   │   └── db.js                 ← reactive 内存库，loadFromBackend() 拉全量
│   ├── store/index.js            ← 认证 + 预约/支付/取消/就诊人/消息（全 async）
│   └── pages/                    ← 17 个页面
│       ├── login / register / reset-password    ← 认证
│       ├── index / notice / department / doctors / schedule / confirm
│       ├── payment                ← 支付页（微信 / 支付宝 + 倒计时）
│       ├── success
│       ├── appointments / appointment-detail    ← 我的预约 / 详情（含倒计时）
│       ├── patients / patient-edit              ← 就诊人管理
│       └── messages / mine
├── backend/
│   ├── app.py                    ← 患者端 FastAPI（8000）+ 后台清理任务
│   ├── admin_app.py              ← 管理端 FastAPI（4000）+ 鉴权中间件
│   ├── admin/index.html          ← 排班维护单页（内嵌登录框）
│   ├── schema.sql                ← 15 张表 DDL
│   ├── database.py               ← 连接 / WAL / 事务 / init_db
│   ├── auth.py                   ← 零依赖 JWT(HS256) + PBKDF2 密码哈希
│   ├── account_service.py        ← 账号-就诊人绑定、默认就诊人
│   ├── card_service.py           ← 就诊卡发卡（卡号规则 + 幂等）
│   ├── services.py               ← 预约/支付/取消/超时释放核心事务
│   ├── models.py                 ← Pydantic 请求体
│   ├── seed.py                   ← 演示数据种子（含虚拟占号患者）
│   ├── routers/
│   │   ├── auth.py               ← 注册/登录/改密/找回/鉴权依赖
│   │   ├── catalog.py            ← 院区/科室/医生
│   │   ├── schedules.py          ← 排班/号源（含惰性清理）
│   │   ├── appointments.py       ← 预约/支付/取消/记录
│   │   ├── patients.py           ← 就诊人（归属校验）
│   │   ├── messages.py           ← 消息与日志
│   │   └── bootstrap.py          ← 按账号聚合全量数据
│   ├── migrate_v2.py             ← 旧模型 → v2 迁移（破坏性，自动备份）
│   ├── fix_fk.py                 ← 悬空外键修复工具
│   ├── 测试脚本（均用 __file__ 相对定位）：smoke_test / v2_e2e / bugcheck_v2 /
│   │   payment_e2e / pay_timeout_e2e / expire_e2e / countdown_logic_test /
│   │   concurrency_pure_test / concurrency_multislot_test / docsync_smoke / auth_selftest
│   ├── requirements.txt / requirements-dev.txt
│   ├── .venv/                    ← Python 虚拟环境（首次运行自动创建，已 gitignore）
│   └── hospital.db               ← SQLite 数据库（运行时生成，已 gitignore）
├── dist/build/h5/                ← 已构建 H5 产物
├── dist/build/app/               ← 已构建 App 资源（离线打包用）
├── pnpm-workspace.yaml           ← workspace + allowBuilds（批准 pnpm 构建脚本）
└── logs/                         ← 运行时日志（已 gitignore）
```

---

## 4. 运行时路径（全部相对，无绝对路径）

| 项 | 位置 | 说明 |
|---|---|---|
| Node | 系统 PATH 中的 `node` | 由 `where node` 校验 |
| pnpm | 系统 PATH 中的 `pnpm` | 由 `where pnpm` 校验 |
| Python | 系统 PATH 中的 `python` | 由 `where python` 校验，3.10+ |
| Python venv | `backend\.venv\` | 首次运行自动创建，已被 `.gitignore` 排除 |
| 数据库 | `backend\hospital.db` | 首次启动自动建库 + 写种子 |
| 日志 | `logs\` | 已被 `.gitignore` 排除 |
| 脚本根定位 | `%~dp0` | `start-dev.bat` / `stop-dev.bat` 均以此定位，可放任意目录 |

> **不要写绝对路径。** 所有脚本与 Python 测试均用 `%~dp0` 或 `os.path.dirname(__file__)` 定位自身，克隆到任何位置都能直接跑。

**环境变量**

| 变量 | 默认 | 说明 |
|---|---|---|
| `ZJU1_JWT_SECRET` | `zju1-appointment-demo-secret-change-me` | JWT 签名密钥，**真实部署必须修改** |
| `ZJU1_TOKEN_TTL` | `604800`（7 天） | token 有效期（秒） |
| `ZJU1_DB_PATH` | `backend/hospital.db` | 数据库路径（测试脚本用它指向临时库） |

---

## 5. 数据库设计（15 张表）

### 5.1 表清单

| # | 表 | 说明 | 行数（种子） |
|---|---|---|---|
| 1 | `t_campus` | 院区（庆春 / 总部一期·余杭 / 之江） | 3 |
| 2 | `t_department` | 科室（按院区独立组织） | 42 |
| 3 | `t_doctor` | 医生（每科室 1 名） | 42 |
| 4 | `t_schedule` | 医生排班（含汇总号源数与 version） | 504 |
| 5 | `t_slot` | 号源明细（最小并发粒度，含 version） | 3024 |
| 6 | `t_patient` | **自然人**（身份证唯一，不含账号信息） | 6 |
| 7 | `t_patient_card` | 就诊卡（一人一卡） | 6 |
| 8 | `t_account` | **账号**（手机号主键，身份证唯一） | 1 |
| 9 | `t_account_patient` | **账号-就诊人绑定**（承载 relation / is_default） | 2 |
| 10 | `t_appointment` | 预约记录（状态机 + 支付状态） | 720 |
| 11 | `t_cancel_record` | 取消记录（release_flag / refund_flag） | 0 |
| 12 | `t_payment` | 支付 / 退费流水 | 720 |
| 13 | `t_notification` | 消息通知 | 0 |
| 14 | `t_operation_log` | 操作日志（只追加） | 0 |
| 15 | `t_admin` | 管理员账号 | 1 |

### 5.2 核心数据模型（v2）

```
t_account(account_no PK, id_card_no UNIQUE, pwd_hash, account_status)
    │  一人一账号：身份证唯一
    │
t_account_patient(account_no, patient_id, relation, is_default, PK(account_no,patient_id))
    │  多对多绑定；relation 1本人/2家属/3朋友
    │  部分唯一索引：UNIQUE(account_no) WHERE relation='1' —— 一个账号只能有一个本人
    │
t_patient(patient_id PK, id_card_no UNIQUE, patient_name, phone, gender, birth_date)
    │  自然人本体，不含任何账号属性
    │
t_patient_card(card_id PK, card_no UNIQUE, patient_id UNIQUE, card_type, campus_id, balance)
       一人一卡：patient_id 唯一
```

**为什么 `relation` 必须在绑定表上**

> 李小宝在妈妈账号下是「家属」，在自己账号下是「本人」——同一人的 relation 因账号视角而异，不能存为自然人的本体属性。

**家属继承机制**

```
妈妈代建李小宝 → t_patient 新建 P20260002
                t_account_patient(18800006362, P20260002, relation=2)
                t_patient_card 自动发卡 KAQY...

李小宝本人注册 → 按身份证匹配到已有 P20260002（复用，不新建）
                t_account 新建账号
                t_account_patient(新账号, P20260002, relation=1)  ← 新增一行
                t_patient_card 复用同一张卡
```

结果：两张绑定记录、同一自然人、同一张卡，各自 relation 独立。

### 5.3 关键状态码

| 字段 | 取值 |
|---|---|
| `t_slot.slot_status` | `0` 可约 / `1` 已占用 / `2` 已释放（停诊） |
| `t_schedule.schedule_status` | `1` 正常 / `2` 停诊 / `3` 已满 |
| `t_appointment.appoint_status` | `0` 待就诊 / `1` 已取消 / `2` 已过期 / `3` 已冻结 |
| `t_appointment.pay_status` | `0` 待支付 / `1` 已支付 / `2` 已退费 / `3` 无需支付 |
| `t_payment.pay_type` | `1` 挂号支付 / `2` 取消退费 |
| `t_payment.pay_channel` | `1` 微信 / `2` 支付宝 |
| `t_account_patient.relation` | `1` 本人 / `2` 家属 / `3` 朋友 |

---

## 6. API 契约

### 6.1 患者端（8000）

除 `/auth/*`、`/health`、`/` 外，全部需要 `Authorization: Bearer <patient token>`。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 注册（手机号 + 身份证实名，成功即登录） |
| POST | `/auth/login` | 登录 |
| GET | `/auth/me` | 当前患者 |
| POST | `/auth/change-password` | 改密（需旧密码） |
| POST | `/auth/reset-password` | 找回密码（手机号 + 身份证双因子） |
| POST | `/auth/logout` | 退出（前端清 token） |
| GET | `/bootstrap` | **按账号聚合**：公共数据 + 本人就诊人/卡/预约/消息/日志 |
| GET | `/campuses` `/departments` `/doctors` | 公共主数据 |
| GET | `/schedules` `/slots` | 排班 / 号源（`/slots` 前先惰性清理超时单） |
| POST | `/appointments` | 预约（body 含 `slot_version`）→ 返回待支付单 |
| GET | `/appointments` | 我的预约（自动限定本人） |
| GET | `/appointments/{id}` | 详情（附 `payments` 流水） |
| POST | `/appointments/{id}/pay` | 支付（`pay_channel`: 1微信 / 2支付宝） |
| POST | `/appointments/{id}/cancel` | 取消（已支付则生成退费流水） |
| GET | `/cancel-records` | 取消记录 |
| GET/POST/PUT | `/patients`、`/patients/{id}`、`/patients/{id}/default` | 就诊人管理 |
| GET | `/patient-cards` | 就诊卡 |
| GET/POST | `/notifications`、`/notifications/{id}/read`、`/notifications/read-all` | 消息 |
| GET | `/operation-logs` | 操作日志（仅本人） |
| GET | `/health` | 健康检查 + 表计数 |
| POST | `/reset-demo` | 重置演示数据 |

### 6.2 管理端（4000）

除 `/admin` 页面与 `/admin/auth/*` 外，需 `Authorization: Bearer <admin token>`（中间件统一校验）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin` | 排班维护单页（匿名可访问，显示登录框） |
| POST | `/admin/auth/login` | 管理员登录 |
| GET | `/admin/auth/me` | 当前管理员 |
| GET | `/admin/catalog` | 院区/科室/医生下拉 |
| GET | `/admin/stats` | 概览（排班/号源/可约/停诊/有效预约） |
| GET | `/admin/schedules` | 排班查询（多条件） |
| GET | `/admin/schedules/{id}/slots` | 号源明细 |
| POST | `/admin/schedules/batch` | 批量生成（按 schedule_id 幂等） |
| PUT | `/admin/schedules/{id}` | 编辑（诊室/挂号费） |
| PATCH | `/admin/schedules/{id}/status` | 停诊 / 复诊 |
| DELETE | `/admin/schedules/{id}` | 删除（有有效预约则 409） |

### 6.3 错误码约定

| code | HTTP | 含义 |
|---|---|---|
| `UNAUTHORIZED` | 401 | 未登录 / token 过期 |
| `BAD_CREDENTIALS` | 401 | 账号或密码错误 |
| `ACCOUNT_EXISTS` | 409 | 手机号已注册 |
| `ID_CARD_EXISTS` | 409 | 身份证已注册账号 |
| `BAD_PHONE` / `BAD_ID_CARD` / `BAD_NAME` | 400 | 注册参数非法 |
| `SLOT_TAKEN` | 409 | 号源被抢占（并发） |
| `DUPLICATE` | 409 | 同就诊人同排班已有有效预约 |
| `ALREADY_PAID` | 409 | 重复支付 |
| `PAY_TIMEOUT` | 409 | 超过 15 分钟支付时限 |
| `TIMEOUT` | 409 | 超过就诊日 00:00 |
| `STATUS` | 409 | 当前状态不允许该操作 |
| `BAD_CHANNEL` | 400 | 支付渠道非 1/2 |
| `FORBIDDEN` | 403 | 跨账号访问他人数据 |
| `SELF_EXISTS` | 409 | 该账号已有本人就诊人 |
| `ALREADY_BOUND` | 409 | 该就诊人已在本账号下 |

---

## 7. 关键业务逻辑

### 7.1 预约（号源级乐观锁）

```sql
-- ① 号源条件更新：版本不符或已占用 → rowcount=0
UPDATE t_slot
SET slot_status='1', version=version+1, lock_time=?, update_time=?
WHERE slot_id=? AND slot_status='0' AND version=?;

-- ② 排班汇总原子自增（不参与并发校验）
UPDATE t_schedule
SET booked_count=booked_count+1, remain_count=remain_count-1, version=version+1
WHERE schedule_id=? AND remain_count>0;
```

两条 rowcount 都必须为 1，否则整体回滚 → `SLOT_TAKEN`。

**为什么锁号源而不是排班**：排班级 version 会让同排班不同号源互相踩踏（实测 5 连发只成功 1 个）；号源级锁下 5/5 全成功，而同一号源仍严格串行（20 并发 1 成功）。

### 7.2 支付（微信 / 支付宝）

```
提交预约 → appoint_status='0' + pay_status='0'（待支付），锁号但不写流水
   ↓ 跳转支付页
选择渠道 → POST /appointments/{id}/pay {pay_channel: "1"|"2"}
   ↓
支付成功 → pay_status='1' + 写 t_payment（pay_type='1'，真实金额 + 渠道 + trade_no）
```

**双时限校验**（缺一不可）：

```python
if is_payment_expired(a["appoint_time"]):        # ① 下单 15 分钟内
    raise BizError("PAY_TIMEOUT", "支付超时（超过 15 分钟），号源已释放，请重新预约")
if datetime.now() >= 就诊日00:00:                 # ② 不晚于就诊日 00:00
    raise BizError("TIMEOUT", "已过就诊时间，无法支付")
```

仅待支付单可被支付；重复支付 → `ALREADY_PAID`；渠道非 1/2 → `BAD_CHANNEL`。

### 7.3 超时未支付自动释放（惰性校验 + 定期兜底）

| 机制 | 触发时机 | 精度 |
|---|---|---|
| **惰性校验** | `GET /slots`、`book_appointment` 抢号前 | 毫秒级（用户视角永远准确） |
| **定期兜底** | 后台 asyncio 每 60 秒全局扫描 | ±60 秒 |

> 核心认知：**"号源能不能约"由惰性校验决定，"数据库状态何时变"由兜底决定。** 不追求"刚好 15:00.000 释放"。

**超时作废的完整动作**（单事务原子完成）

- 预约 `appoint_status` 0→1，`cancel_reason='超时未支付自动取消'`
- 排班 `booked_count-1` / `remain_count+1` / `version+1`，满号恢复为正常
- 号源 `slot_status` 1→0、`version+1`，清空 `appointment_id` / `lock_time`
- 写 `t_cancel_record`（operator=`system`，release_flag=1，refund_flag=0）
- 写操作日志（biz_type=`03`）

**后台任务**（`app.py` 的 `lifespan`）

```python
async def _expire_loop():
    while True:
        n = expire_unpaid_appointments(15)      # 全局清理
        if n: print(f"[expire] 已释放 {n} 个超时未支付预约的号源")
        await asyncio.sleep(60)
```

### 7.4 取消预约

- 前置：`appoint_status='0'` 且未过就诊日 00:00（否则 `TIMEOUT`）
- 状态 0→1，号源回补（`booked_count-1` / `remain_count+1` / 双向 version+1）
- 已支付 → 写退费流水（`pay_type='2'`，**退费渠道沿用原支付渠道**），预约 `pay_status='2'`
- 待支付 → 只改状态，**不产生退费流水**
- 写取消记录 + 日志 + 通知

### 7.5 就诊卡规则

- 卡号规则：`KA` + 院区码(2) + 日期(8) + 流水(6)，如 `KAQY20261214000001`
- 一人一卡：`t_patient_card.patient_id UNIQUE`
- 发卡幂等：`ensure_card_for_patient()` 已有卡直接返回，无卡才创建
- 注册、新增就诊人时自动调用

### 7.6 管理端排班生成

- `schedule_id` = `PB{YYYYMMDD}{doctor_id}{period}`，已存在则跳过（幂等）
- 每个排班按 `total_count` 生成对应号源，时段按 A/P 各 6 个半小时循环
- 停诊：可约 slot → `'2'`，`schedule_status='2'`
- 复诊：slot `'2'`→`'0'`，按可约数重算 `remain_count` 与 `schedule_status`

---

## 8. 认证鉴权

### 8.1 实现方式（零依赖）

- **JWT**：标准库手写 HS256（base64url + HMAC-SHA256），不引入 jose/pyjwt
- **密码**：PBKDF2-HMAC-SHA256，12 万次迭代，格式 `pbkdf2_sha256$iter$salt$hash`
- **载荷**：`{sub, role, account_no, patient_id, iat, exp}`

### 8.2 双角色隔离

| 角色 | 用途 | 保护范围 |
|---|---|---|
| `patient` | 患者端 | `app.py` 的 6 个业务 router 挂 `Depends(current_user)` |
| `admin` | 管理端 | `admin_app.py` 中间件拦截全部 `/admin/*` API |

跨角色使用 token → 401。

### 8.3 前端 token 流转

```
登录/注册成功 → setToken(uni storage: zju1-token)
   ↓
api.js request() 自动加 Authorization: Bearer
   ↓
401 → clearToken() → onUnauthorized() → reLaunch 登录页
```

`App.vue` 启动调 `initAuth()`：有 token 则 `/auth/me` 校验，成功拉数据，失败跳登录。

### 8.4 演示凭据

| 角色 | 账号 | 密码 |
|---|---|---|
| 患者 | `18800006362` | `123456` |
| 管理员 | `admin` | `admin123` |

找回密码需身份证 `33010219900615324X`（李媛）。

---

## 9. 多账号数据隔离

### 9.1 `/bootstrap` 过滤规则

| 数据 | 过滤依据 |
|---|---|
| 院区 / 科室 / 医生 / 排班 / 号源 | 公共，全量返回 |
| `t_patient` | `JOIN t_account_patient WHERE account_no=?`，带 `relation` / `is_default` / `card` |
| `t_patient_card` / `t_appointment` / `t_cancel_record` / `t_payment` / `t_notification` | 当前账号名下 patient_id 集合 |
| `t_operation_log` | `operator_id = account_no` |

### 9.2 接口级越权防护

- `/patients`：只返回绑定的人；`{id}` 详情/修改校验绑定关系，跨账号 → 403；新增归属由 token 决定（忽略客户端传值）
- `/appointments`：预约、列表、详情、支付、取消均校验 patient 归属
- `/notifications`：列表/已读/全部已读均校验归属
- 同账号只能一个「本人」：应用层 409 + DB 层 `UNIQUE(account_no) WHERE relation='1'`

---

## 10. 前端要点

### 10.1 数据流

```
后端 /bootstrap  →  db.js reactive 缓存（12 张表原地 splice）
                        ↓
              页面 computed 读 db().t_xxx（无需改动）
                        ↓
              store 写操作 → REST → loadFromBackend() 刷新
```

保留同步 `db()` 接口，页面 computed 零改动，这是当初能平滑迁移的关键设计。

### 10.2 页面刷新策略

| 页面 | 刷新时机 |
|---|---|
| `appointments` / `appointment-detail` / `payment` | `onShow` 调 `store.refresh()`（静默，失败不打扰） |
| `payment` / `appointment-detail` | 每秒 tick 计算倒计时，超时瞬间自动 refresh |

> 全量 17 个页面中仅这 3 个需要；其余页面数据来自 `/bootstrap`，切换时缓存已是最新。

### 10.3 支付倒计时

- 基于 `appoint_time + 15min` 计算剩余，`mm:ss` 每秒刷新
- 剩余 ≤ 0 或后端已作废 → 按钮禁用、显示「支付已超时，号源已释放」
- 支付页与预约详情页**都有**倒计时（详情页曾有遗漏，已补）

---

## 11. 验证记录

### 11.1 测试脚本清单

| 脚本 | 覆盖 | 结果 |
|---|---|---|
| `smoke_test.py` | 建库/种子/乐观锁/重复拦截/取消回补/三表一致 | PASS |
| `v2_e2e.py` | 账号/绑定/一人一卡/家属继承/跨账号 403 | 37 项 PASS |
| `bugcheck_v2.py` | 两端全接口冒烟（预约/就诊人/消息/管理端） | 28 项 PASS |
| `payment_e2e.py` | 微信/支付宝支付、重复支付、渠道校验、退费 | 23 项 PASS |
| `expire_e2e.py` | 超时释放（惰性 + 兜底）、未超时不误杀 | 22 项 PASS |
| `pay_timeout_e2e.py` | 支付双时限、边界 14 分钟、不生成流水 | 10 项 PASS |
| `countdown_logic_test.py` | 倒计时纯逻辑边界 | 8 项 PASS |
| `concurrency_pure_test.py` | 20 人抢同一号源 → 无超卖 | PASS |
| `concurrency_multislot_test.py` | 5 人抢不同号源 → 5/5 成功 | PASS |
| `auth_selftest.py` | JWT/密码哈希自检 | PASS |
| `docsync_smoke.py` | 全链路冒烟（登录→预约→支付→取消→管理端） | 20 项 PASS |

> 注意：`payment_e2e.py` 等依赖 `httpx`（`requirements-dev.txt`），部分用 `fastapi.testclient`。
> 所有测试脚本已改为 `os.path.dirname(os.path.abspath(__file__))` 定位自身，**可在任意目录运行**。

### 11.1.1 环境与构建验证（2026-12-14）

| 验证项 | 结果 |
|---|---|
| `pnpm install` 全新安装 | `Done in 56.7s`，`EXIT=0`，无 `ERR_PNPM_IGNORED_BUILDS` |
| `pnpm run build:h5` | `DONE Build complete.` |
| `uni build -p app` | `DONE Build complete.`，产物 0.95 MB |
| `start-dev.bat` 全流程 | 环境检查通过 → 三端口 `[UP]` → 接口全 200 |
| `4000/admin` / `8000/health` / `5000/` | HTTP 200 / 200 / 200 |
| App 产物内容 | appid `__UNI__A383877`、无硬编码 IP、服务器地址运行时配置 |

### 11.2 关键实测数据

| 场景 | 结果 |
|---|---|
| 20 人并发抢同一号源 | 1 成功 / 19 `SLOT_TAKEN`，号源仅 1 条有效预约 |
| 5 人并发抢同排班 5 个不同号源 | **5/5 全成功**（修复前仅 1/5） |
| 超时后支付 | 409 `PAY_TIMEOUT`，不生成流水 |
| 14 分钟时支付 | 200 成功（边界内） |
| 种子数据一致性 | 720 预占号源 ↔ 720 预约 ↔ 720 流水，`booked_count` 100% 吻合 |
| 全库外键 | `PRAGMA foreign_key_check` 无异常，无悬空外键 |

### 11.3 数据自洽性（2026-12-14 复核）

```
t_campus 3 / t_department 42 / t_doctor 42 / t_schedule 504 / t_slot 3024
t_patient 6（2 演示 + 4 虚拟占号）/ t_account 1 / t_account_patient 2 / t_patient_card 6
t_appointment 720 / t_payment 720（微信 486 / 支付宝 234）
t_slot 已占用 720 / 可约 2304
```

---

## 12. 启动与停止

### 12.1 一键（推荐）

双击 `start-dev.bat`，脚本窗口停在**前台**显示进度，服务在**后台运行**：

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

**刻意不用 `--reload`**：uvicorn reload 会派生 watchdog 子进程，后台模式下清理不干净；改为代码更新后重启脚本。

停止：双击 `stop-dev.bat`（按端口 `taskkill /T /F` 杀进程树 + 清理孤儿 spawn + 复查端口）。

### 12.2 手动启动

在**仓库根目录**执行（`$ROOT` 自动取当前目录，无需改路径）：

```powershell
$ROOT = (Get-Location).Path          # 在仓库根目录运行即可
$PY   = "$ROOT\backend\.venv\Scripts\python.exe"

# 管理端 4000
Start-Process -FilePath $PY -ArgumentList "-m","uvicorn","admin_app:app","--host","0.0.0.0","--port","4000" -WorkingDirectory "$ROOT\backend"
# 患者端 8000
Start-Process -FilePath $PY -ArgumentList "-m","uvicorn","app:app","--host","0.0.0.0","--port","8000" -WorkingDirectory "$ROOT\backend"
# 前端 5000
Start-Process -FilePath "node" -ArgumentList "$ROOT\node_modules\@dcloudio\vite-plugin-uni\bin\uni.js","-p","h5" -WorkingDirectory $ROOT
```

> `node` / `pnpm` 直接用系统 PATH 中的命令，不要写安装路径。

### 12.3 前端构建

在仓库根目录执行：

```powershell
pnpm run build:h5      # 产出 dist/build/h5/
pnpm run build:app     # 产出 dist/build/app（离线打包用）
```

> **必须在项目目录执行**，在父目录会报 `ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND`。

---

## 13. 已知问题 / 注意事项

1. **沙箱端口清理**：DSH 沙箱内部分进程受隔离保护，`taskkill` 可能报"进程未找到"但端口仍 LISTENING；用户桌面双击 bat 无此问题。
2. **三个端口均监听 `0.0.0.0`**：局域网可访问，无 HTTPS、无速率限制，**仅供课程演示**，详见 13.2 安全影响。
3. **Vite 代理仅 dev/preview 生效**：`BASE_URL='/api'` 依赖 `vite.config.js` 的 proxy；纯静态部署（无 Vite）需改回绝对地址或配真实反代。
4. **JWT 默认密钥与演示密码写在代码里**：真实部署必须改 `ZJU1_JWT_SECRET` 并重置密码。
5. **支付是模拟的**：只记录流水，未对接真实微信/支付宝网关。
6. **两进程共用 SQLite**：依赖 WAL + `BEGIN IMMEDIATE`，已验证串行化；高并发生产场景应换 PostgreSQL。
7. **种子只生成未来 14 天排班**：库放超过 14 天后所有排班过期，需重新执行 `init_db(force=True)` + `seed_database()`。**这是最容易踩的坑**——页面显示"该时段未排班"通常就是这个原因。
8. **测试脚本有过日期硬编码教训**：曾用固定日期导致跨午夜必然失败，现已改为动态取「就诊日晚于今天」的排班，并从测试患者已有预约中排除，避免互相污染。新增测试请遵循此模式。
9. **签到就诊 / 候诊叫号**：用户明确不做，未纳入范围。
10. **App 端服务器地址不再硬编码**：`src/utils/api.js` 的 App 分支不再写死 IP，改为登录页填写并存入 `uni` storage（key `bookslot-server`），未填时提示「请先填写服务器地址」。H5 仍走相对 `/api` + Vite 代理，不受影响。
11. **`.bat` 文件必须纯 ASCII**：Windows `cmd` 默认按 GBK 解析批处理，UTF-8 中文会被截断成乱码命令。详见 13.5。

### 13.6 新设备克隆后的首次运行

仓库已做到**零绝对路径**，但仍需满足前置依赖（Node / pnpm / Python 均在 PATH）。首次双击 `start-dev.bat` 会自动完成 `pnpm install` 与 venv 创建。

**已知待清理项**：`backend/` 下有 7 个历史数据库备份被误提交（`hospital.db.bak-*` / `hospital.db.premigrate-*` 等）。原因是 `.gitignore` 的 `*.db` 匹配不到这些后缀。它们**不影响运行**，可安全删除，或补 `.gitignore` 规则后从索引移除：

```bat
git rm --cached backend/hospital.db.*
```

**App（Android）额外注意**：APK 里不预置服务器地址，装好后需在登录页填写运行后端的电脑地址（如 `http://192.168.1.10:5000`），且手机与电脑须在同一局域网、后端保持运行。

### 13.1 破坏性迁移遗留教训

1. **外键悬空**：SQLite 的 `ALTER TABLE ... RENAME` 会把其他表指向它的外键自动改写成*旧表名*。若直接 rename 再 drop，`t_appointment.card_id`、`t_cancel_record/t_payment/t_notification.patient_id`、`t_slot.appointment_id` 会残留指向 `t_patient_old` / `t_patient_card_old` / `t_appointment_broken`，导致所有 INSERT 报 `no such table`。修复方式见 `migrate_v2.py`（先 DROP 引用表，最后统一重建）与 `fix_fk.py`（通用修复）。
2. **循环外键插入顺序**：`t_slot.appointment_id` ↔ `t_appointment.slot_id` 互相引用。种子插入顺序必须是：号源（appointment_id 留空）→ 预约 → UPDATE 回填；`init_db(force=True)` 的 DROP 阶段需先 `PRAGMA foreign_keys = OFF`。
3. **`t_schedule` 无 `slot_time`**：`/appointments` 列表曾误 JOIN `t_schedule` 取该字段报 500，实际已冗余在 `t_appointment` 上。

### 13.2 监听 0.0.0.0 的安全影响

三端口已从 `127.0.0.1` 改为 `0.0.0.0`，**任何能连到本机网络的人都可以访问**。课程演示场景通常在同一可信局域网内，风险可控，但必须知道以下几点。

#### 当前暴露面

| 风险项 | 现状 | 影响 |
|---|---|---|
| **管理端无二次防护** | `/admin` 页面匿名可访问（显示登录框），登录即可改排班/删排班 | 局域网内任何人只要知道 `admin/admin123` 就能操作后台 |
| **演示账号写死** | 患者 `18800006362/123456`、管理员 `admin/admin123` 硬编码在 `seed.py` | 密码可被猜到，等于无认证 |
| **JWT 默认密钥** | `zju1-appointment-demo-secret-change-me` 写在 `auth.py` 默认值 | 知道密钥即可伪造任意用户 token |
| **CORS 全放开** | `allow_origins=["*"]` | 任意网页都能调用 API |
| **`POST /reset-demo` 无鉴权保护** | 任何人可调，会清空并重建整库 | 演示数据随时被清掉 |
| **Swagger 文档公开** | `/docs` 列出全部接口 | 便于他人直接试探接口 |

#### 若只在局域网做课程演示

风险可接受，但建议至少做这两项：

1. **改 JWT 密钥**（防止伪造 token）
   ```powershell
   $env:ZJU1_JWT_SECRET = "换成你自己的随机长字符串"
   ```
   注意：改后已签发的 token 全部失效，需重新登录。

2. **演示结束就关服务**（`stop-dev.bat`），不要让它在后台长期跑。

#### 若要给多人长期访问（同宿舍/同实验室）

按优先级补强：

1. **改掉两个演示密码**：`seed.py` 里 `DEMO_PATIENT_PASSWORD` / `DEMO_ADMIN_PASSWORD` 改为强密码，然后重建库。
2. **收窄 CORS**：`app.py` / `admin_app.py` 的 `allow_origins` 从 `["*"]` 改为具体来源（如 `["http://192.168.x.x:5000"]`）。
3. **给 `/reset-demo` 加 admin 鉴权**，或干脆在演示期临时注释该路由。
4. **防火墙只放行必要端口**：Windows 首次启动 node/uvicorn 会弹窗询问，选择"专用网络"而非"公用网络"，避免把服务暴露到不可信网络（如咖啡馆 WiFi）。
5. **不在公网环境使用**：本项目无 HTTPS、无速率限制、无登录失败锁定，直接暴露公网等于送人头。

#### 若只想本机用

改回去即可，两处：

```bat
rem start-dev.bat：删掉 --host 0.0.0.0（uvicorn 默认 127.0.0.1）
rem vite.config.js：删掉 server.host / preview.host 两行
```

### 13.3 管理端筛选的两个 bug（已修复）

用浏览器实测管理端 `/admin` 排班查询时发现并修复：

**bug1：院区/科室/医生下拉框只有「全部」一项**

- 现象：筛选框无法选出院区、科室、医生，只能选状态
- 根因：`doAdminLogin()` 登录成功后只调 `loadAll()`，没调 `loadCatalog()`；末尾启动逻辑用 `restoreSession().then(() => { if (getToken()) loadCatalog() })` 判断，但登录流程不经过该分支，导致 `CAT` 始终为空
- 修复：`doAdminLogin()` 与 `restoreSession()` 内部都改为 `await loadCatalog()` 后再 `loadAll()`；删除末尾重复且判断有误的调用
- 验证：下拉框正确显示 3 院区 / 42 科室 / 42 医生；选院区后科室与医生下拉自动级联过滤

**bug2：列表只显示 200 条，与统计的 504 条不符**

- 现象：统计卡片显示「排班总数 504」，列表标题却显示「共 200 条」
- 根因：后端 `GET /admin/schedules` 的 `limit` 参数默认 200（`Query(200, ge=1, le=1000)`），前端 `loadSchedules()` 未传该参数
- 修复：`loadSchedules()` 显式 `q.set('limit', '1000')`
- 验证：列表显示 504 条；院区筛选 168 条；院区+科室 12 条；三个院区 168×3 = 504 与总数一致

> 教训：分页上限类参数在前端必须显式传递，否则「统计总数」与「列表条数」会长期不一致，且不易察觉（界面无报错）。

### 13.4 pnpm 10+ 安装「假失败」（已修复）

> 现象：`pnpm install` 输出 `Progress: resolved 495, reused 0, downloaded 495, added 495, done`，依赖**全部装好了**，但最后抛 `ERR_PNPM_IGNORED_BUILDS` 并且**退出码为 1**，`start-dev.bat` 据此判定安装失败、中断启动。

**根因**：pnpm 10+ 默认禁止依赖执行 `postinstall` 脚本（供应链安全策略）。`core-js` / `esbuild` 这类包带构建脚本，未被批准时会警告 —— 但这个警告状态也会让 pnpm 返回退出码 1。

**修复三处**

1. **`start-dev.bat` 不再看退出码，改查实际产物**
   ```bat
   call pnpm install
   popd
   rem pnpm 在"安装成功但有未批准构建脚本"时也返回 1，不能当失败
   if not exist "%ROOT%node_modules\@dcloudio\vite-plugin-uni" ( ... goto :fail )
   if not exist "%ROOT%node_modules\vue" ( ... goto :fail )
   ```

2. **`pnpm-workspace.yaml` 批准构建脚本 —— 键名是 `allowBuilds`**

   | 写法 | pnpm 11 结果 |
   |---|---|
   | `package.json` 的 `pnpm.onlyBuiltDependencies` | ❌ 完全不读，还会报 WARN |
   | `pnpm-workspace.yaml` 的 `onlyBuiltDependencies` | ❌ 未生效 |
   | `pnpm-workspace.yaml` 的 **`allowBuilds`** | ✅ 生效 |

   ```yaml
   packages:
     - '.'

   allowBuilds:
     core-js: true
     core-js-pure: true
     esbuild: true

   verifyDepsBeforeRun: false
   ```
   `packages: - '.'` 必须保留，否则 pnpm 不把该文件当 workspace 配置读取。

3. **`package.json` 移除无效的 `pnpm` 字段**，消除 WARN 噪音。

**验证**：移除 `node_modules` 后重装 —— `Done in 56.7s using pnpm v11.28.3`，`EXIT=0`，无 `ERR_PNPM_IGNORED_BUILDS`；`build:h5` 通过；`start-dev.bat` 三端口正常拉起。

> 教训：判断命令成功与否时，**优先验证实际产物**，而不是只看退出码。安全策略类警告常与失败共用非零退出码。

### 13.5 start-dev.bat 的中文编码陷阱（已修复）

> 现象：脚本一运行就报 `'nodejs.org' is not recognized`、`'rrorlevel' is not recognized`、`The system cannot find the batch label specified - fail`。

**根因**：`.bat` 文件保存为 **UTF-8 无 BOM**，而 Windows `cmd` 默认按 **GBK** 解析批处理。中文注释/提示的多字节序列被错误截断后，碎片被当成命令执行，连 `goto :fail` 的标签都找不到。

**修复**：脚本全部改为**纯 ASCII**（非 ASCII 字节数 = 0），并加 `chcp 65001`。Windows 批处理里这是最稳的做法。

> 教训：`.bat` 里不要写中文。需要中文界面时，用 `chcp 65001` + 文件存为 **带 BOM 的 UTF-8**，且要实测；最保险还是纯英文。

### 13.7 Vite 崩溃：EBUSY 监听原子写临时目录（已修复）

> 现象：三端启动一切正常，跑一段时间后**前端 5000 突然消失**，`logs/frontend.err.log` 里是：

```
Error: EBUSY: resource busy or locked, watch '...\BookSlot\.HANDOFF.md.25824.3e8dddcb-....tmpdir\HANDOFF.md.tmp'
    at FSWatcher.<computed> (node:internal/fs/watchers:321:19)
```

**根因**：编辑器/Agent 保存文件时走**原子写** —— 先在项目根建 `<文件名>.<pid>.<uuid>.tmpdir/` 临时目录写副本，再 rename 覆盖目标。Vite（chokidar）把这个临时目录也纳入 watch，当目录被删或文件句柄仍被占用时，`FSWatcher` 抛 `EBUSY`，**整个 dev server 进程直接退出**（不是单个页面报错，是端口消失）。

**修复**：`vite.config.js` 增加 `server.watch.ignored`，把临时目录、纯文档、后端目录、日志、构建产物全部排除出监听范围：

```js
const watchIgnored = [
  '**/.*.tmpdir/**',   // 原子写临时目录（崩溃根因）
  '**/.*.tmp/**',
  '**/*.tmp',
  '**/logs/**',
  '**/backend/**',     // 后端不归 Vite 热更，且 .venv 内文件极多
  '**/dist/**',
  '**/unpackage/**',
  '**/*.md'            // 交接文档频繁改动，与前端构建无关
]
// server: { ..., watch: { ignored: watchIgnored } }
```

**验证**：手动在项目根建 `.HANDOFF.md.<pid>.<uuid>.tmpdir/HANDOFF.md.tmp` 再删除（完全复刻原崩溃场景），修复后 vite 进程存活、`http://127.0.0.1:5000/` 仍 200，`frontend.err.log` 为空。

> 教训：**dev server 的 watch 范围要给「非源码」画清边界**。文件监听器把工具链的临时文件当源码盯，任何一次编辑器保存都可能变成整个服务的停机事故，而且日志只在 `err.log` 尾部，极易被当成"电脑卡了"。

---

## 14. 待办与优先级

| 优先级 | 事项 | 状态 |
|---|---|---|
| P0 | 前后端数据连通 | ✅ |
| P0 | 后台管理端（排班维护） | ✅ |
| P0 | 数据模型 v2（账号/绑定/一人一卡 + 迁移） | ✅ |
| P0 | 真实支付流程（微信 / 支付宝） | ✅ |
| P0 | 支付超时自动释放（惰性 + 兜底） | ✅ |
| P0 | 号源级并发控制 | ✅ |
| P1 | 认证鉴权（JWT 双角色） | ✅ |
| P1 | 患者自助注册 | ✅ |
| P1 | 多账号数据隔离 | ✅ |
| P1 | 支付/详情页倒计时 | ✅ |
| P2 | 患者端微信小程序适配（`dev:mp-weixin`） | 未做 |
| P2 | 部署文档（Nginx + systemd） | 未做 |
| P2 | pytest 单元测试扩充 | 未做 |
| P3 | 排班批量生成后的自动清理（过期排班归档） | 未做 |

---

## 15. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-02 | 初始版本：前端原型识别 + FastAPI/SQLite 后端骨架 + venv |
| 2026-12-02 | 前后端数据连通（bootstrap 聚合 + api.js + store async） |
| 2026-12-02 | 后台管理端完成（admin_app.py + admin/index.html，端口 4000） |
| 2026-12-02 | 一键脚本纳入 4000 端口 + 交接文档建立 |
| 2026-12-02 | 认证鉴权（零依赖 JWT + PBKDF2、双角色、登录/找回密码、22 项验证） |
| 2026-12-02 | 患者自助注册（身份证 GB11643 校验、注册即登录、自动发卡、12 项验证） |
| 2026-12-02 | 修复多账号数据串显（/bootstrap 与各接口按账号过滤，22 项隔离验证） |
| 2026-12-02 | **数据模型 v2（破坏性）**：拆出 t_account / t_account_patient，一人一卡，卡号规则化 |
| 2026-12-02 | 修复 v2 遗留缺陷（外键悬空、/appointments 误取 s.slot_time、旧模型冲突） |
| 2026-12-02 | 修复种子数据一致性（预占号源同步生成 720 预约 + 720 流水 + 4 虚拟患者） |
| 2026-12-02 | 新增真实支付流程（预约转待支付 → 微信/支付宝 → 支付成功才写流水） |
| 2026-12-02 | 实现超时释放双机制（惰性校验 + 后台 60 秒兜底） |
| 2026-12-02 | 乐观锁下沉到号源级（同排班不同号源并发从 1/5 → 5/5） |
| 2026-12-02 | Vite 代理同域（`BASE_URL=/api`，无 CORS） |
| 2026-12-03 | 支付超时双校验 + 三页面 onShow 刷新 + 详情页倒计时 |
| 2026-12-14 | **文档 v3.0 重写**：修正路径（zju1-appointment → BookSlot）、表数量（12→15）、补充快速上手与踩坑清单；重建过期演示库 |
| 2026-12-14 | **修复 pnpm 安装误判与 bat 编码陷阱**：pnpm 10+ 因未批准构建脚本返回退出码 1 被误当失败（改为查产物）；`pnpm-workspace.yaml` 改用 `allowBuilds` 键；`start-dev.bat` 改纯 ASCII 避免 GBK 截断 |
| 2026-12-14 | **修复管理端筛选两个 bug**：下拉框未加载院区/科室/医生（登录后未调 loadCatalog）、列表被后端 limit=200 截断（前端未传 limit）；浏览器实测验证 |
| 2026-12-14 | **三端口改监听 `0.0.0.0`**：后端 uvicorn 加 `--host 0.0.0.0`，Vite 加 `server.host`/`preview.host`；局域网 IP 实测四入口全 200，15 项业务链路验证通过；补充 13.2 安全影响说明 |
| 2026-12-14 | **文档 v3.1：去绝对路径 + 补充新特性**：清除文档与脚本中全部绝对路径；App 端服务器地址改为运行时配置（登录页填写）；新增 pnpm 配置要点、测试脚本清单、环境验证记录 |
| 2026-12-14 | **修复 Vite EBUSY 崩溃**：`vite.config.js` 增加 `server.watch.ignored`，排除原子写临时目录 `.xxx.tmpdir/`、`*.md`、`backend/`、`logs/`、`dist/`；复刻崩溃场景实测通过，前端 5000 恢复稳定（详见 13.7） |

---

**一句话交接**：

1. 装好 Node.js 18+ / pnpm 10+ / Python 3.10+（都在 PATH 里）
2. 进仓库根目录，双击 `start-dev.bat`（首次会自动 install + 建 venv）
3. 患者端 `localhost:5000`（`18800006362`/`123456`），管理端 `127.0.0.1:4000/admin`（`admin`/`admin123`）

数据落 `backend/hospital.db`（自动生成）。**若页面显示"未排班"，重建种子库（种子只覆盖未来 14 天）** —— 方法见 0 节或 `POST /reset-demo`。
APK 装到手机后需在登录页填后端电脑的局域网地址。
