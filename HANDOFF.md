# 浙大一院预约挂号系统 — 结构化交接文档

> 版本: 1.0  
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

**不在范围内**：签到就诊/候诊流程（用户明确不做）、支付网关对接、短信网关、登录鉴权体系。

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
│   │   ├── api.js                ← 所有 REST 调用，BASE_URL=http://127.0.0.1:8000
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

---

## 8. API 契约

### 8.1 患者端（8000）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/bootstrap` | 一次返回全部 12 表 + currentPatientId |
| GET | `/health` | 健康检查 + 表计数 |
| GET | `/campuses` `/departments` `/doctors` | 院区/科室/医生 |
| GET | `/schedules` `/slots` | 排班/号源查询 |
| POST | `/appointments` | 预约（乐观锁防超卖） |
| POST | `/appointments/{id}/cancel` | 取消预约 |
| GET/POST/PUT | `/patients` | 就诊人管理 |
| GET/POST | `/notifications` | 消息通知 |
| POST | `/reset-demo` | 重置演示数据 |

### 8.2 管理端（4000）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin` | 排班维护单页 |
| GET | `/admin/catalog` | 院区/科室/医生下拉数据 |
| GET | `/admin/stats` | 数据概览 |
| GET | `/admin/schedules` | 排班查询（多条件过滤） |
| GET | `/admin/schedules/{id}/slots` | 号源明细 |
| POST | `/admin/schedules/batch` | 批量生成排班（幂等） |
| PUT | `/admin/schedules/{id}` | 编辑排班 |
| PATCH | `/admin/schedules/{id}/status` | 停诊/复诊 |
| DELETE | `/admin/schedules/{id}` | 删除排班（有预约则 409） |

---

## 9. 关键业务逻辑

### 9.1 预约（乐观锁防超卖）

```sql
UPDATE t_schedule
SET booked_count=booked_count+1, remain_count=remain_count-1, version=version+1
WHERE schedule_id=? AND remain_count>0 AND version=?;
UPDATE t_slot SET slot_status='1', appointment_id=?
WHERE slot_id=? AND slot_status='0';
```

两条 SQL 影响行数都必须为 1，否则事务回滚，前端提示"号源被抢占"。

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

---

## 11. 已知问题 / 注意事项

1. **沙箱环境端口清理**：DSH 沙箱内部分进程受隔离保护，`taskkill` 可能报"进程未找到"但端口仍 LISTENING；用户桌面双击 bat 无此问题。
2. **前端 BASE_URL 硬编码**：`src/utils/api.js` 中 `BASE_URL='http://127.0.0.1:8000'`，部署到服务器需改为实际域名/IP。
3. **无鉴权**：管理端和患者端 API 均无登录鉴权，仅适用于本地演示/内网原型。
4. **管理端与患者端共用 DB**：两进程同时写依赖 SQLite WAL + `BEGIN IMMEDIATE`，已验证串行化正常。
5. **签到就诊流程**：用户明确不做，未纳入范围。

---

## 12. 待办与优先级

| 优先级 | 事项 | 状态 |
|---|---|---|
| P0 | 前后端数据连通 | ✅ 完成 |
| P0 | 后台管理端（排班维护，4000） | ✅ 完成 |
| P0 | 结构化交接文档 | ✅ 完成 |
| P1 | 登录鉴权（JWT） | 未做 |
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

---

**一句话交接**：双击 `start-dev.bat` 启动三端，管理端在 `http://127.0.0.1:4000/admin` 维护排班，患者端在 `http://localhost:5000/` 预约，所有数据落地 `backend/hospital.db`。
