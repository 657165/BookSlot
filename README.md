# BookSlot · 浙大一院预约挂号系统

前后端分离的预约挂号系统：**uni-app Vue3 患者端 + FastAPI/SQLite 后端 + 独立后台管理端**，数据真实落库，覆盖「号源查询 → 预约挂号 → 在线支付 → 取消退费」完整闭环。

> 完整的技术细节、踩坑记录与验证清单见 [HANDOFF.md](HANDOFF.md)。

---

## 快速开始

```bat
cd /d "C:\Users\657165\Desktop\软件工程\BookSlot"
start-dev.bat
```

| 端 | 地址 | 演示账号 |
|---|---|---|
| 患者端 H5 | http://localhost:5000/ | `18800006362` / `123456` |
| 患者端 API 文档 | http://127.0.0.1:8000/docs | — |
| 后台管理端 | http://127.0.0.1:4000/admin | `admin` / `admin123` |

**三个端口均监听 `0.0.0.0`**，局域网内其他设备（手机、同学电脑）可用本机 IP 访问：

```powershell
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' }
# 假设得到 192.168.x.x，则访问：
#   患者端   http://192.168.x.x:5000/
#   API 文档 http://192.168.x.x:8000/docs
#   管理端   http://192.168.x.x:4000/admin
```

前端走相对 `/api` 由 Vite 代理转发，用 IP 访问**无需改任何配置**。

> ⚠️ 服务已对局域网开放，且无 HTTPS / 无速率限制 / 演示密码写死在种子中。**仅供课程演示**，不要暴露到公网。风险清单与加固建议见 [HANDOFF.md 13.2](HANDOFF.md)。

停止：`stop-dev.bat`

> ⚠️ **页面显示"未排班"？** 种子只生成未来 14 天排班，库放久了会过期。重建方法见下方「重置数据」。

---

## 功能

**患者端**

- 首页 → 预约须知 → 选院区/科室 → 选医生 → 选日期时段 → 选就诊人 → 确认 → 支付 → 预约成功
- 我的预约（状态筛选）、预约详情（含支付倒计时）、取消预约（二次确认 + 原因）
- 就诊人管理（新增/编辑、实名校验、设默认）、消息通知、个人中心
- 登录 / 注册（手机号 + 身份证实名）/ 找回密码 / 改密 / 退出

**后台管理端**

- 数据概览、排班查询（院区/科室/医生/状态/日期）
- 批量生成排班（按 `schedule_id` 幂等）
- 编辑排班（诊室/挂号费）、停诊/复诊、删除排班
- 号源明细查看

---

## 核心业务规则

| 规则 | 实现 |
|---|---|
| 3 院区 × 14 科室，科室医生按院区独立 | 依据浙大一院官网科室导航整理，每科室配 1 名专属医生 |
| 提前 14 天放号，上下午各 6 个半小时号源 | 排班含轮休与上午/下午交替，号源时段一一对应无重复 |
| **号源级乐观锁防超卖** | `t_slot.version` + 条件更新；同一号源严格 1 人，同排班不同号源可并发 |
| 同就诊人同排班仅 1 条有效预约 | `DUPLICATE` 拦截 |
| **一人一账号、一人一卡** | `t_account.id_card_no UNIQUE`、`t_patient_card.patient_id UNIQUE` |
| 一个账号只能有一个「本人」 | 应用层 409 + DB 部分唯一索引双保险 |
| 下单 15 分钟未支付自动释放 | 惰性校验 + 后台 60 秒兜底 |
| 取消时限：就诊日 00:00 前 | 超时返回 `TIMEOUT` |
| 取消退费按原渠道 | 微信支付的退到微信，支付宝的退到支付宝 |
| 预约记录软删除 | 只改状态，不做物理删除 |

---

## 技术栈

| 层 | 技术 |
|---|---|
| 患者端 | uni-app + Vue3 + Vite 5 |
| 后端 | FastAPI + Uvicorn + Pydantic v2 |
| 数据库 | SQLite（WAL + `BEGIN IMMEDIATE`） |
| 认证 | 零依赖：标准库手写 HS256 JWT + PBKDF2-HMAC-SHA256 |

---

## 数据模型（v2，15 张表）

```
t_account(account_no PK, id_card_no UNIQUE, pwd_hash)          一人一账号
    │
t_account_patient(account_no, patient_id, relation, is_default) 绑定关系（多对多）
    │      ↑ UNIQUE(account_no) WHERE relation='1' —— 一个账号只能一个本人
    │
t_patient(patient_id PK, id_card_no UNIQUE, ...)               自然人（不含账号信息）
    │
t_patient_card(card_no UNIQUE, patient_id UNIQUE, ...)         一人一卡
```

**关键设计**：`relation` 存在绑定表上而非自然人表——同一人在妈妈账号下是「家属」，在自己账号下是「本人」，不能存为本体属性。

**家属继承**：孩子被父母代建为就诊人后，本人用自己手机号注册时会自动复用同一条就诊人档案和同一张就诊卡，两个账号各自持有独立的关系。

**卡号规则**：`KA` + 院区(2) + 日期(8) + 流水(6)，如 `KAQY20261214000001`。

其余业务表：`t_campus`、`t_department`、`t_doctor`、`t_schedule`、`t_slot`、`t_appointment`、`t_cancel_record`、`t_payment`、`t_notification`、`t_operation_log`、`t_admin`。

---

## 支付流程

```
提交预约 → pay_status='0'（待支付）—— 锁号，不写资金流水
   ↓ 跳转支付页（显示 15 分钟倒计时）
选择渠道 → 微信(1) / 支付宝(2)
   ↓
支付成功 → pay_status='1' + 写 t_payment（金额 + 渠道 + 交易号）
```

- 待支付预约**没有**资金流水，支付成功才写
- 重复支付 → `ALREADY_PAID`；渠道非 1/2 → `BAD_CHANNEL`
- **双时限**：下单 15 分钟内 + 不晚于就诊日 00:00，超时返回 `PAY_TIMEOUT`
- 超时未支付 → 自动作废 + 释放号源 + 写取消记录
- 已支付取消 → 按原渠道退费；待支付取消 → 无退费

---

## 并发控制

三道防线：

1. `BEGIN IMMEDIATE` —— SQLite 写锁串行化
2. `t_slot.version` —— 号源级乐观锁
3. `WHERE slot_status='0'` —— 条件更新兜底

**实测**：

| 场景 | 结果 |
|---|---|
| 20 人并发抢同一号源 | 1 成功 / 19 `SLOT_TAKEN`，无超卖 |
| 5 人并发抢同排班 5 个不同号源 | 5/5 全成功 |

---

## 目录结构

```
BookSlot/
├── HANDOFF.md                    ← 完整交接文档（技术细节/踩坑/验证）
├── start-dev.bat / stop-dev.bat  ← 一键启停
├── vite.config.js                ← /api 代理到 8000（同域，无 CORS）
├── src/
│   ├── utils/api.js              ← REST 封装，自动 Bearer，401 跳登录
│   ├── utils/db.js               ← reactive 缓存，/bootstrap 拉全量
│   ├── utils/auth-store.js       ← 401 回调桥接
│   ├── store/index.js            ← 认证 + 业务事务（全 async）
│   └── pages/                    ← 17 个页面
├── backend/
│   ├── app.py / admin_app.py     ← 患者端(8000) / 管理端(4000)
│   ├── auth.py                   ← JWT + PBKDF2
│   ├── account_service.py        ← 账号-就诊人绑定
│   ├── card_service.py           ← 发卡（卡号规则 + 幂等）
│   ├── services.py               ← 预约/支付/取消/超时释放
│   ├── schema.sql / seed.py      ← 15 张表 DDL / 演示种子
│   ├── routers/                  ← 7 个路由模块
│   ├── admin/index.html          ← 排班维护单页
│   ├── migrate_v2.py / fix_fk.py ← 迁移与修复工具
│   └── hospital.db               ← SQLite（运行时生成）
└── dist/build/h5/                ← H5 构建产物
```

---

## 手动运行

```powershell
$ROOT = "C:\Users\657165\Desktop\软件工程\BookSlot"
$PY   = "$ROOT\backend\.venv\Scripts\python.exe"
$NODE = "C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"
$PNPM = "C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs"

# 后端（管理员端 4000 / 患者端 8000）
Start-Process -FilePath $PY -ArgumentList "-m","uvicorn","admin_app:app","--port","4000" -WorkingDirectory "$ROOT\backend"
Start-Process -FilePath $PY -ArgumentList "-m","uvicorn","app:app","--port","8000" -WorkingDirectory "$ROOT\backend"

# 前端 5000
cd $ROOT
& $NODE $PNPM run dev:h5
& $NODE $PNPM run build:h5   # 产出 dist/build/h5/
```

> 前端构建**必须在项目目录执行**，在父目录会报 `ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND`。

---

## 重置数据

种子只生成未来 14 天排班，久置后会全部过期（页面显示"未排班"）：

```powershell
cd "C:\Users\657165\Desktop\软件工程\BookSlot\backend"
& ".\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'.'); from database import init_db; from seed import seed_database; init_db(force=True); print(seed_database(reset=True))"
```

或在患者端「我的 → 重置演示数据」（调 `POST /reset-demo`）。

---

## 验证

所有测试脚本在 `backend/` 下，需先启动服务。

| 脚本 | 覆盖 | 结果 |
|---|---|---|
| `smoke_test.py` | 建库/种子/乐观锁/重复拦截/取消回补/三表一致 | PASS |
| `v2_e2e.py` | 账号/绑定/一人一卡/家属继承/跨账号 403 | 37 项 PASS |
| `bugcheck_v2.py` | 两端全接口冒烟 | 28 项 PASS |
| `payment_e2e.py` | 微信/支付宝、重复支付、渠道校验、退费 | 23 项 PASS |
| `expire_e2e.py` | 超时释放（惰性 + 兜底） | 22 项 PASS |
| `pay_timeout_e2e.py` | 支付双时限、14 分钟边界、不生成流水 | 10 项 PASS |
| `countdown_logic_test.py` | 倒计时纯逻辑边界 | 8 项 PASS |
| `concurrency_pure_test.py` | 20 人抢同一号源 | 无超卖 |
| `concurrency_multislot_test.py` | 5 人抢不同号源 | 5/5 成功 |
| `auth_selftest.py` | JWT / 密码哈希自检 | PASS |

部分脚本依赖 `httpx`（见 `requirements-dev.txt`）。

---

## 说明与限制

- **支付是模拟的**：只记录资金流水，未对接真实微信/支付宝网关。
- **演示凭据写死在种子中**：真实部署须改 `ZJU1_JWT_SECRET` 环境变量并重置密码。
- **找回密码用手机号 + 身份证双因子**，无短信网关。
- **前端 `BASE_URL='/api'`** 依赖 Vite 代理；纯静态部署需改绝对地址或配真实反代。
- **三端口监听 `0.0.0.0`**：局域网可访问，无 HTTPS、无速率限制、演示密码硬编码。**仅供课程演示，勿暴露公网**。详见 [HANDOFF.md 13.2](HANDOFF.md)。
- **两进程共用 SQLite**：已用 WAL + `BEGIN IMMEDIATE` 验证串行化；高并发生产场景应换 PostgreSQL。
- **未实现**：签到就诊 / 候诊叫号（明确不做）、微信小程序适配、Nginx 部署文档、pytest 单元测试。
- 违约限制（一周取消 4 次 / 四周 6 次 / 三月爽约 3 次冻结）仅在须知中展示，`patient_status` 字段已预留但未接入自动计数。
