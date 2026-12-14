# 浙大一院预约挂号系统后端（FastAPI + SQLite）

依据《浙大一院预约挂号系统_层次结构图与数据库表结构设计(2).docx》实现的后端骨架：12 张业务表、乐观锁防超卖、预约/取消事务、消息通知与操作日志。前端原型 `src/` 可通过 HTTP 接入。

## 技术栈

- Python 3.10+，本项目使用 `backend/.venv` 虚拟环境
- FastAPI + Uvicorn + Pydantic v2
- SQLite 3（WAL 模式，`PRAGMA foreign_keys=ON`）

## 目录结构

```
backend/
├─ app.py            # FastAPI 入口：CORS、生命周期、路由挂载、/health、/reset-demo
├─ database.py       # 连接、WAL/外键、事务工具、init_db
├─ schema.sql        # 12 张业务表 SQLite DDL
├─ seed.py           # 前端 buildSeed() 迁移：3 院区/42 科室/42 医生/14 天排班
├─ services.py       # 核心事务：预约、取消、就诊人、消息（纯 sqlite3，可独立测）
├─ models.py         # Pydantic 请求体
├─ routers/          # catalog / schedules / appointments / patients / messages
├─ requirements.txt
└─ smoke_test.py     # 自检脚本
```

## 安装与启动

在 `backend/` 目录下执行（依赖系统 PATH 中的 `python`，需 3.10+）：

```powershell
cd backend
```

```powershell
# 首次创建虚拟环境（已存在可跳过）
python -m venv .venv

# 安装依赖
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt

# 启动服务
& ".\.venv\Scripts\python.exe" -m uvicorn app:app --host 0.0.0.0 --port 8000
```

> 通常不需要手动执行以上步骤 —— 仓库根目录的 `start-dev.bat` 会自动完成 venv 创建与依赖安装。

打开 Swagger 文档：<http://127.0.0.1:8000/docs>

数据库文件默认在 `backend/hospital.db`，可用环境变量 `ZJU1_DB_PATH` 覆盖。首次启动自动建库并写入种子；`POST /reset-demo` 恢复初始状态。

## API 一览

| 分组 | 方法 | 路径 | 说明 |
|---|---|---|---|
| 主数据 | GET | `/campuses`、`/departments`、`/doctors`（支持筛选参数） | 院区→科室→医生级联查询 |
| 号源查询 | GET | `/schedules`、`/slots?schedule_id=` | 列表读汇总表，下单前取 `version` |
| 预约挂号 | POST | `/appointments` | 乐观锁扣号 + 预约单 + 支付流水 + 通知 + 日志 |
| 预约查询 | GET | `/appointments?patient_id=&status=` | 我的预约（状态筛选） |
| 取消预约 | POST | `/appointments/{id}/cancel` | 状态流转 + 号源回补 + 取消记录 + 通知 |
| 患者服务 | GET/POST/PUT | `/patients` | 就诊人管理（自动建就诊卡） |
| 消息通知 | GET/POST | `/notifications`、`/notifications/{id}/read` | 消息列表与已读 |
| 运维 | GET/POST | `/health`、`/reset-demo` | 健康检查与重置演示数据 |

## 关键设计

- **防超卖**：`book_appointment()` 用 `BEGIN IMMEDIATE` 开启事务，先 `UPDATE t_schedule ... WHERE remain_count>0 AND version=?`，再 `UPDATE t_slot ... WHERE slot_status='0'`，两处 `rowcount==1` 才提交；否则 409 返回 `SLOT_TAKEN`。
- **前端规则平移**：同患者同排班唯一有效预约（`DUPLICATE`）、患者冻结（`PATIENT_FROZEN`）、就诊日 00:00 前可取消（`TIMEOUT`）。
- **取消事务**：状态 0→1、号源回补、取消记录 `release_flag=1`、通知、日志在同一事务完成；`pay_status=1` 时额外写退费流水。
- **字段差异说明**：文档 `account_no` 标 UK 但业务允许一账号多就诊人，DDL 改为普通索引；`t_schedule` UK1 改为 `(doctor_id, visit_date, visit_period)` 以允许同日同时段多医生出诊；保留前端的 `t_doctor.fee`、`t_appointment.slot_time` 等迁移字段。

## 自检

```powershell
& ".\.venv\Scripts\python.exe" smoke_test.py
# 输出 SMOKE TEST PASSED 表示建库、种子、预约、冲突拦截、取消回补全部通过
```
