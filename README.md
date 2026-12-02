# 浙大一院预约挂号系统（uni-app Vue3 · 演示版）

按小组设计文档实现的预约挂号系统，前后端分离架构：uni-app Vue3 患者端 + FastAPI/SQLite 后端 + 独立后台管理端，数据真正落库，JWT 认证鉴权。范围到「预约成功 / 取消预约」，线下就诊环节未开发。参考 `114gh.com` 的真实挂号流程，按小组数据库设计（12 张表、乐观锁号源）落地。

**演示账号**：患者 `18800006362` / `123456`（找回密码用身份证 `330102199006153241`）；管理后台 `admin` / `admin123`（`http://127.0.0.1:4000/admin`）。也可在登录页点「立即注册」用手机号+身份证自助注册，注册成功直接登录。

## 功能流程

首页 → 预约挂号须知（须勾选同意）→ 选院区/科室 → 选医生 → 选就诊日期/时段（号源分可约/已满/未排班）→ 选就诊人 → 确认信息（再次勾选规则）→ 预约成功凭单。

附属功能：我的预约（状态筛选）、预约详情与取消（二次确认 + 取消原因）、就诊人管理（新增/编辑、实名校验）、消息通知、个人中心（重置演示数据）。

## 关键业务规则（已实现）

- 三个院区（庆春 / 总部一期·余杭 / 之江）各 14 个门诊科室，科室、医生按院区独立组织；科室与医生依据浙大一院官网科室导航（www.zy91.com/department）整理，每个科室配一名专属医生。
- 提前 14 天放号，按医生生成排班与号源，含轮休与上午/下午交替；每个上午/下午各 6 个号源，对应 6 个连续半小时时段（上午 08:00–11:00，下午 13:30–16:30），号段时间一一对应无重复。
- 乐观锁防超卖：`version` 不一致或号源已满时拒绝提交（提示"号源被抢占"）。
- 同就诊人同排班只允许 1 条有效预约。
- 取消时限：就诊日 00:00（即就诊日前一天 24:00）前；超时拒绝。
- 取消事务：状态改已取消 + 号源回补 + 写取消记录 + 通知；已缴费则补退费流水。
- 预约记录保留（软删除风格），不做物理删除。

## 目录结构

```
zju1-appointment/
├─ index.html / package.json / vite.config.js / pnpm-workspace.yaml
├─ start-dev.bat / stop-dev.bat      # 前后端一键启动 / 停止脚本
├─ src/
│  ├─ main.js / App.vue / pages.json / manifest.json / uni.scss
│  ├─ utils/api.js       # FastAPI 访问层（uni.request 封装，BASE_URL=/api 走 Vite 代理，自动带 Bearer token）
│  ├─ utils/db.js        # 前端内存缓存：/bootstrap 一次拉全表，reactive 原地更新
│  ├─ utils/auth-store.js # 401 回调桥接（避免 api.js 与 store 循环依赖）
│  ├─ store/index.js     # 认证 + 预约/取消/就诊人/消息：全部 async 走后端 REST
│  └─ pages/             # 16 个页面（含 login / register / reset-password）
├─ backend/
│  ├─ app.py             # 患者端 FastAPI 入口（CORS、lifespan 建库+种子、鉴权依赖）
│  ├─ admin_app.py       # 管理端 FastAPI 入口（端口 4000，/admin 单页 + 鉴权中间件）
│  ├─ auth.py            # 零依赖 JWT(HS256) + PBKDF2 密码哈希
│  ├─ schema.sql         # 12 张业务表 + t_admin DDL
│  ├─ seed.py            # 3 院区 / 42 科室医生 / 14 天排班号源 / 演示账号种子
│  ├─ services.py        # 预约/取消核心事务（乐观锁、号源回补）
│  ├─ routers/           # 7 个路由：auth/bootstrap/catalog/schedules/appointments/patients/messages
│  ├─ admin/index.html   # 管理端排班维护单页（含登录框）
│  ├─ auth_e2e.py        # 鉴权端到端验证（22 项）
│  ├─ auth_selftest.py   # JWT/密码哈希自检
│  ├─ requirements-dev.txt # 测试依赖（httpx）
│  ├─ .venv/             # Python 虚拟环境
│  └─ hospital.db        # SQLite 数据库（运行时生成，可 reset-demo 重建）
└─ dist/build/h5/        # 已构建的 H5 静态产物
```

数据层已改为真实后端：前端启动 `App.onLaunch → store.initAuth()` 先校验本地 token（无 token 跳登录页），登录后调 `GET /bootstrap` 一次性同步 12 张表到 reactive 缓存；此后每次写操作（预约、取消、就诊人增删改、消息已读、重置）都走对应 REST 端点并在成功后刷新缓存。`api.js` 自动附带 `Authorization: Bearer`，401 时清 token 跳登录页。SQLite 数据库落盘在 `backend/hospital.db`，「我的 → 重置演示数据」调 `POST /reset-demo` 重建。

认证鉴权：患者端与管理端各自独立登录，JWT（Bearer Token）保护全部业务接口，双角色隔离（跨角色访问 401）。零依赖实现——标准库手写 HS256 JWT + PBKDF2 密码哈希。管理后台在 `http://127.0.0.1:4000/admin`（页面匿名可见登录框，业务接口需 admin token）。JWT 密钥可用环境变量 `ZJU1_JWT_SECRET` 覆盖（默认仅演示用）。

患者自助注册：登录页「立即注册」→ 手机号 + 真实姓名 + 身份证号 + 密码。后端校验手机号格式与身份证 GB11643 校验位，自动解析生日/性别，手机号与身份证均唯一，注册成功直接签发 token 进入首页，并自动发放一张就诊卡。

多账号数据隔离：`/bootstrap` 及就诊人、预约、消息等接口均按登录账号的绑定关系过滤——只会看到自己账号下的就诊人与业务记录，跨账号读写返回 403。基础数据（院区/科室/医生/排班/号源）为公共数据。

数据模型 v2：账号（`t_account`，手机号登录、身份证唯一）、自然人（`t_patient`，身份证唯一）、绑定关系（`t_account_patient`，承载 relation 与默认就诊人）、就诊卡（`t_patient_card`，一人一卡）。同一个自然人可被多个账号绑定，各自的关系独立：例如孩子先被父母代建为「家属」，本人后来用自己的手机号注册，会自动继承同一个就诊人档案和同一张就诊卡。卡号规则 `KA + 院区(2) + 日期(8) + 流水(6)`，如 `KAQY20261202000003`。

种子数据完全自洽：预占号源（720 个）都配有真实的预约单与支付流水，`booked_count` 与实际预约记录一致；另有 4 名虚拟患者代表"其他就诊人"（不建账号，不可登录）。

支付流程：提交预约只锁号（`pay_status='0'` 待支付），跳转支付页选择**微信**或**支付宝**完成缴费；支付成功才写入资金流水（含交易号与渠道）。超时 15 分钟未支付自动作废并释放号源；取消已支付预约会按原渠道生成退费流水。

超时释放采用**惰性校验 + 定期兜底**：查号源与抢号时先就地作废超时单（保证用户视角永远准确，精确到毫秒），后台再每 60 秒全局清理一次（清理无人访问的过期单，允许几十秒延迟）。

并发抢号使用**号源级乐观锁**（`t_slot.version`）：同一号源严格只能 1 人抢到（无超卖），同排班下不同号源可并发预约互不影响。另有 `BEGIN IMMEDIATE` 写锁串行化与条件更新兜底，共三道防线。

支付超时：支付页与预约详情页均显示倒计时（15 分钟），到期按钮禁用并提示号源已释放；后端 `pay_appointment` 同时校验「下单 15 分钟内」与「不晚于就诊日 00:00」，超时返回 `PAY_TIMEOUT` 且不产生资金流水。关键页面（我的预约 / 预约详情 / 支付页）均在 `onShow` 时静默刷新，保证状态与后端一致。

## 一键启动（前后端）

在项目根目录双击 `start-dev.bat`，或执行：

```bat
cd /d "C:\Users\657165\Desktop\软件工程\zju1-appointment"
start-dev.bat
```

脚本会先检查环境与端口占用，然后分别弹出两个窗口启动前后端：

- 患者端 API：<http://127.0.0.1:8000/docs>
- 后台管理端：<http://127.0.0.1:4000/admin>（admin / admin123）
- 前端 H5：<http://127.0.0.1:5000/>（首次编译约 40-60 秒，手机号 18800006362 / 123456 登录）

停止服务：双击 `stop-dev.bat`，或执行：

```bat
stop-dev.bat
```

脚本会按端口结束前后端进程，并清理 vite/uni 子进程；若提示端口被占用，先运行 `stop-dev.bat` 再启动。

## 手动运行

Node/PNPM 使用 DSH 自带运行时：

```powershell
$node = "C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"
$pnpm = "C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs"

# 前端 H5（端口 5000，见 src/manifest.json 的 h5.devServer.port）
cd "C:\Users\657165\Desktop\软件工程\zju1-appointment"
& $node $pnpm install        # 已装好可跳过
& $node $pnpm run dev:h5     # http://127.0.0.1:5000/
& $node $pnpm run build:h5   # 产出 dist/build/h5/

# 后端（另开一个终端）
cd "C:\Users\657165\Desktop\软件工程\zju1-appointment\backend"
& ".\.venv\Scripts\python.exe" -m uvicorn app:app --reload --port 8000
```

直接用浏览器打开 `dist/build/h5/index.html`（需通过 HTTP 服务，file:// 会有跨域限制）。

## 验证

- `build:h5` 通过（Compiler 5.37 vue3）。
- 后端 `smoke_test.py` 通过：建库、种子、乐观锁预约、重复拦截、旧版本拦截、取消回补。
- 端到端 HTTP 全链路通过：预约 → 重复/旧版本拦截 → 取消 → 号源回补（remain/booked/version/slot 状态正确回滚）→ 退费流水 → reset-demo。
- `GET /bootstrap` 返回 12 张表 + `currentPatientId`，`/health` 返回各表计数。
- 鉴权自检 `auth_selftest.py` 通过；`auth_e2e.py` 22 项端到端全 PASS（未登录/错密码/登录/角色隔离/篡改token/改密码/找回密码/管理端登录等）；真实 HTTP（Vite 代理）链路复核通过。
- 注册与隔离并入 `v2_e2e.py`（原 `register_e2e.py` / `isolation_e2e.py` 已随模型升级移除）。
- v2 模型 `v2_e2e.py` 37 项全 PASS：一人一号/一人一卡、卡号格式、家属注册继承同人同卡、DB 层拒第二本人、跨账号 403、隔离与找回密码。
- `smoke_test.py`（v2 重写）PASS：种子计数、t_patient 无账号列、一人一卡唯一约束、乐观锁与取消回补。
- 旧库升级：`python migrate_v2.py --check` 检查，`python migrate_v2.py` 执行（自动备份 `hospital.db.premigrate-*`）。若外键异常，用 `python fix_fk.py` 修复。
- 两端排查 `bugcheck_v2.py` 28 项全 PASS：预约全链路、就诊人增改/默认切换、消息已读、管理端接口。
- 种子一致性（`smoke_test.py` 断言）：720 预占号源 ↔ 720 预约单 ↔ 720 支付流水，`booked_count` 与实际预约 100% 吻合。
- 支付流程 `payment_e2e.py` 23 项全 PASS：待支付预约无流水、微信/支付宝支付、重复支付拦截、非法渠道拒绝、取消退费渠道沿用。
- 超时释放 `expire_e2e.py` 22 项全 PASS：惰性清理、全局兜底、未超时不误杀、抢号时惰性释放后可被他人抢到。
- 并发抢号：20 人抢同一号源 → 1 成功 19 拒绝（无超卖）；5 人抢同排班 5 个不同号源 → 5/5 全成功。
- 支付超时 `pay_timeout_e2e.py` 10 项全 PASS：超时返回 `PAY_TIMEOUT` 且不生成流水、14 分钟边界内可付、就诊日已过返回 `TIMEOUT`。
- 倒计时逻辑 `countdown_logic_test.py` 8 项边界全 PASS。

## 说明

- 数据落在真实 SQLite（`backend/hospital.db`），前端通过 FastAPI 读写；支付状态固定"无需支付"（退费流水仍会生成）。
- 登录鉴权为演示实现：JWT 默认密钥与演示密码写在代码/种子中，真实部署须改 `ZJU1_JWT_SECRET` 并重置密码；找回密码用手机号+身份证双因子（无短信网关）。
- 前端 `BASE_URL` 在 `src/utils/api.js` 为 `/api`，由 `vite.config.js` 的 proxy 转发到后端 8000（模拟生产同域，无 CORS 问题）；纯静态部署（无 Vite dev/preview）时需改回绝对地址或配真实反代。
- 违约限制（一周取消4次/四周6次/三月爽约3次冻结）在须知中展示，冻结状态字段 `patient_status` 已预留，未接入自动计数。
- 后端是细粒度 REST + 一个 `/bootstrap` 聚合引导接口：读全表用引导接口一次同步（保持页面 computed 同步响应式），写操作走各自端点。
