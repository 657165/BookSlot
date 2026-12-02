# 浙大一院预约挂号系统（uni-app Vue3 · 演示版）

按小组设计文档实现的预约挂号系统，前后端分离架构：uni-app Vue3 前端 + FastAPI/SQLite 后端，数据真正落库。范围到「预约成功 / 取消预约」，线下就诊环节未开发。参考 `114gh.com` 的真实挂号流程，按小组数据库设计（12 张表、乐观锁号源）落地。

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
│  ├─ utils/api.js       # FastAPI 访问层（uni.request 封装，BASE_URL 指向 8000）
│  ├─ utils/db.js        # 前端内存缓存：/bootstrap 一次拉全表，reactive 原地更新
│  ├─ store/index.js     # 预约/取消/就诊人/消息：全部 async 走后端 REST
│  └─ pages/             # 13 个页面
├─ backend/
│  ├─ app.py             # FastAPI 入口（CORS、lifespan 自动建库+种子）
│  ├─ schema.sql         # 12 张 SQLite 表 DDL
│  ├─ seed.py            # 3 院区 / 42 科室医生 / 14 天排班号源种子
│  ├─ services.py        # 预约/取消核心事务（乐观锁、号源回补）
│  ├─ routers/           # 6 个路由：bootstrap/catalog/schedules/appointments/patients/messages
│  ├─ .venv/             # Python 虚拟环境
│  └─ hospital.db        # SQLite 数据库（运行时生成，可 reset-demo 重建）
└─ dist/build/h5/        # 已构建的 H5 静态产物
```

数据层已改为真实后端：前端启动时 `App.onLaunch → store.bootstrap()` 调 `GET /bootstrap` 一次性同步 12 张表到 reactive 缓存；此后每次写操作（预约、取消、就诊人增删改、消息已读、重置）都走对应 REST 端点并在成功后刷新缓存。SQLite 数据库落盘在 `backend/hospital.db`，「我的 → 重置演示数据」调 `POST /reset-demo` 重建。

## 一键启动（前后端）

在项目根目录双击 `start-dev.bat`，或执行：

```bat
cd /d "C:\Users\657165\Desktop\软件工程\zju1-appointment"
start-dev.bat
```

脚本会先检查环境与端口占用，然后分别弹出两个窗口启动前后端：

- 后端 API：<http://127.0.0.1:8000/docs>
- 前端 H5：<http://127.0.0.1:5000/>（首次编译约 40-60 秒）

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

## 说明

- 数据落在真实 SQLite（`backend/hospital.db`），前端通过 FastAPI 读写；支付状态固定"无需支付"（退费流水仍会生成）。
- 前端 `BASE_URL` 在 `src/utils/api.js`，H5 本地预览指向 `127.0.0.1:8000`；部署小程序/线上时需改为实际域名。
- 违约限制（一周取消4次/四周6次/三月爽约3次冻结）在须知中展示，冻结状态字段 `patient_status` 已预留，未接入自动计数。
- 后端是细粒度 REST + 一个 `/bootstrap` 聚合引导接口：读全表用引导接口一次同步（保持页面 computed 同步响应式），写操作走各自端点。
