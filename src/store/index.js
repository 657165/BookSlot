import { reactive } from 'vue'
import { db, loadFromBackend, now, pad } from '../utils/db'
import {
  apiBookAppointment, apiCancelAppointment, apiAddPatient, apiUpdatePatient,
  apiMarkMessageRead, apiMarkAllRead
} from '../utils/api'

const state = reactive({
  flow: {
    campusId: '',
    deptId: '',
    doctorId: '',
    scheduleId: '',
    slotId: '',
    version: 0,       // 乐观锁版本号，进入时段页时记录
    patientId: '',
    agreed: false
  },
  accountNo: '18800006362',
  ready: false,
  error: ''
})

export function resetFlow() {
  state.flow = {
    campusId: '', deptId: '', doctorId: '', scheduleId: '', slotId: '',
    version: 0, patientId: '', agreed: false
  }
}

/** 应用启动时调用一次：从后端拉取全表。 */
export async function bootstrap() {
  try {
    await loadFromBackend()
    state.ready = true
    state.error = ''
    return true
  } catch (e) {
    state.error = e.message || '数据加载失败'
    return false
  }
}

export function currentPatient() {
  const d = db()
  return d.t_patient.find(p => p.patient_id === state.flow.patientId) ||
    d.t_patient.find(p => p.patient_id === d.currentPatientId) || d.t_patient[0]
}

/**
 * 本人（relation='1'）在系统中应保持唯一：一个账号只对应一个实名本人。
 * excludeId 用于编辑场景 —— 排除自身后判断是否已有其他「本人」。
 */
export function canSetSelf(excludeId) {
  return !db().t_patient.some(p => p.relation === '1' && p.patient_id !== excludeId)
}

/** 预约：POST /appointments，成功后刷新缓存。返回 { ok, code, message, appointment? } */
export async function bookAppointment() {
  const f = state.flow
  try {
    const appointment = await apiBookAppointment({
      patient_id: f.patientId,
      schedule_id: f.scheduleId,
      slot_id: f.slotId,
      version: f.version,
      channel: '1'
    })
    await loadFromBackend()
    return { ok: true, appointment }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '预约失败' }
  }
}

/** 取消预约：POST /appointments/{id}/cancel，成功后刷新缓存。 */
export async function cancelAppointment(appointmentId, reason) {
  try {
    await apiCancelAppointment(appointmentId, reason)
    await loadFromBackend()
    return { ok: true }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '取消失败' }
  }
}

export async function addPatient(payload) {
  const res = await apiAddPatient({ ...payload, account_no: state.accountNo })
  await loadFromBackend()
  return res.patient_id
}

export async function updatePatient(id, payload) {
  const row = await apiUpdatePatient(id, payload)
  await loadFromBackend()
  return row
}

export async function markMessageRead(msgId) {
  await apiMarkMessageRead(msgId)
  await loadFromBackend()
}

export async function markAllRead() {
  const patient = currentPatient()
  if (patient && patient.patient_id) {
    await apiMarkAllRead(patient.patient_id)
    await loadFromBackend()
  }
}

// log / notify 由后端事务统一写入，前端不再直接操作这两张表。
// 保留导出占位以兼容旧的 import。
export function log() {}
export function notify() {}

export default {
  state, resetFlow, bootstrap, currentPatient,
  bookAppointment, cancelAppointment, addPatient, updatePatient,
  canSetSelf, markMessageRead, markAllRead, log, notify
}
