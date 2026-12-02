/**
 * utils/db.js —— 前端内存数据缓存（数据源为后端 FastAPI）
 *
 * 保留同步的 db() 接口，11 个页面的 computed 无需改动；
 * 启动时 loadFromBackend() 从 /bootstrap 一次拉取 12 张表并原地更新 reactive 数组，
 * 之后每次写操作成功再刷新一次，保证号源/预约状态始终与 SQLite 一致。
 */

import { reactive } from 'vue'
import { fetchBootstrap, apiResetDemo } from './api'

function now() {
  return new Date().toISOString()
}

function pad(n, len) {
  return String(n).padStart(len, '0')
}

function dateKey(d) {
  const y = d.getFullYear()
  const m = pad(d.getMonth() + 1, 2)
  const day = pad(d.getDate(), 2)
  return `${y}-${m}-${day}`
}

function addDays(days, base) {
  const d = base ? new Date(base) : new Date()
  d.setHours(0, 0, 0, 0)
  d.setDate(d.getDate() + days)
  return d
}

const TABLES = [
  't_campus', 't_department', 't_doctor', 't_schedule', 't_slot',
  't_patient', 't_patient_card', 't_appointment', 't_cancel_record',
  't_payment', 't_notification', 't_operation_log'
]

function emptyDB() {
  const d = { meta: { version: 3 }, currentPatientId: '' }
  TABLES.forEach(t => { d[t] = [] })
  return d
}

let _db = null
let _loading = null

export function initDB() {
  if (!_db) _db = reactive(emptyDB())
  return _db
}

/** 从后端同步全表；原地 splice 保持 reactive 引用与页面 computed 响应式。 */
export function loadFromBackend() {
  if (!_db) initDB()
  if (!_loading) {
    _loading = fetchBootstrap()
      .then(data => {
        TABLES.forEach(t => {
          const rows = Array.isArray(data[t]) ? data[t] : []
          const arr = _db[t]
          arr.splice(0, arr.length, ...rows)
        })
        _db.currentPatientId = data.currentPatientId || ''
        return _db
      })
      .catch(err => {
        console.error('[db] 从后端加载数据失败', err)
        throw err
      })
      .finally(() => { _loading = null })
  }
  return _loading
}

/** 页面 onLoad 中需要立即读到数据时等待加载完成。 */
export function waitForBootstrap() {
  return _loading || loadFromBackend()
}

export function db() {
  if (!_db) initDB()
  return _db
}

/** 重置演示数据：后端重建种子后重新同步。 */
export async function resetDB() {
  await apiResetDemo()
  await loadFromBackend()
  return _db
}

export { now, dateKey, addDays, pad }
