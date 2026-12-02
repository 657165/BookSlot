import { reactive } from 'vue'
import { db, loadFromBackend, now, pad } from '../utils/db'
import { getToken, setToken, clearToken, apiRegister, apiLogin, apiMe, apiLogout, apiChangePassword, apiResetPassword,
  apiBookAppointment, apiPayAppointment, apiCancelAppointment, apiAddPatient, apiUpdatePatient,
  apiMarkMessageRead, apiMarkAllRead } from '../utils/api'
import { setUnauthorizedHandler } from '../utils/auth-store'

const state = reactive({
  flow: {
    campusId: '', deptId: '', doctorId: '', scheduleId: '', slotId: '',
    version: 0,        // 排班级版本（仅参考）
    slotVersion: 1,    // 号源级乐观锁版本（提交时校验）
    patientId: '', agreed: false
  },
  accountNo: '',
  displayAccount: '',
  patientName: '',
  isLogged: false,
  authReady: false,   // 启动时的 token 校验是否完成
  ready: false,
  error: ''
})

export function resetFlow() {
  state.flow = {
    campusId: '', deptId: '', doctorId: '', scheduleId: '', slotId: '',
    version: 0, slotVersion: 1, patientId: '', agreed: false
  }
}

/** 应用启动：有 token 先校验 /auth/me，成功再拉业务数据；失败清 token 跳登录。 */
export async function initAuth() {
  setUnauthorizedHandler(handleUnauthorized)
  const token = getToken()
  if (!token) {
    state.isLogged = false
    state.authReady = true
    return false
  }
  try {
    const me = await apiMe()
    applyLoginInfo(me)
    state.isLogged = true
    state.authReady = true
    await loadFromBackend()
    state.ready = true
    return true
  } catch (e) {
    clearToken()
    state.isLogged = false
    state.authReady = true
    state.error = ''
    return false
  }
}

function handleUnauthorized() {
  state.isLogged = false
  state.ready = false
  state.authReady = true
  clearToken()
  uni.reLaunch({ url: '/pages/login/login' })
}

function applyLoginInfo(info) {
  state.accountNo = info.account_no || ''
  state.displayAccount = info.display_account || state.accountNo
  state.patientName = info.patient_name || ''
  state.flow.patientId = info.patient_id || ''
}

/** 注册：调 /auth/register，成功后同登录态直接进入首页。 */
export async function register(payload) {
  try {
    const res = await apiRegister(payload)
    setToken(res.token)
    applyLoginInfo(res)
    state.isLogged = true
    state.error = ''
    await loadFromBackend()
    state.ready = true
    uni.reLaunch({ url: '/pages/index/index' })
    return { ok: true }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '注册失败' }
  }
}

/** 登录：调 /auth/login，存 token，拉业务数据。 */
export async function login(accountNo, password) {
  try {
    const res = await apiLogin(accountNo, password)
    setToken(res.token)
    applyLoginInfo(res)
    state.isLogged = true
    state.error = ''
    await loadFromBackend()
    state.ready = true
    uni.reLaunch({ url: '/pages/index/index' })
    return { ok: true }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '登录失败' }
  }
}

/** 退出：通知后端（best-effort）后清 token 跳登录页。 */
export async function logout() {
  try { await apiLogout() } catch (e) {}
  clearToken()
  state.isLogged = false
  state.ready = false
  state.accountNo = ''
  state.patientName = ''
  resetFlow()
  uni.reLaunch({ url: '/pages/login/login' })
}

export async function changePassword(oldPassword, newPassword) {
  try {
    await apiChangePassword(oldPassword, newPassword)
    return { ok: true }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '修改失败' }
  }
}

export async function resetPassword(accountNo, idCardNo, newPassword) {
  try {
    await apiResetPassword(accountNo, idCardNo, newPassword)
    return { ok: true }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '重置失败' }
  }
}

/** 兼容旧代码：已登录状态下刷新全表。 */
/** 页面 onShow 时静默刷新：失败不打扰用户（保留旧数据），仅首次加载报错。 */
export async function refresh() {
  try {
    await loadFromBackend()
    state.ready = true
    return true
  } catch (e) {
    return false
  }
}

/** 兼容旧代码：显式刷新并在失败时记录 error。 */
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

/** 就诊人：relatiton 来自绑定表；同一账号只能有一个「本人」。 */
export function canSetSelf(excludeId) {
  return !db().t_patient.some(
    p => p.relation === '1' && p.patient_id !== excludeId
  )
}

export async function bookAppointment() {
  const f = state.flow
  try {
    const appointment = await apiBookAppointment({
      patient_id: f.patientId, schedule_id: f.scheduleId, slot_id: f.slotId,
      slot_version: f.slotVersion, version: f.version, channel: '1'
    })
    await loadFromBackend()
    return { ok: true, appointment }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '预约失败' }
  }
}

/** 支付：1=微信 2=支付宝。成功后刷新缓存。 */
export async function payAppointment(appointmentId, payChannel) {
  try {
    const res = await apiPayAppointment(appointmentId, payChannel)
    await loadFromBackend()
    return { ok: true, result: res }
  } catch (e) {
    return { ok: false, code: e.code || 'HTTP', message: e.message || '支付失败' }
  }
}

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
  // 归属由后端 token 决定，无需再传 account_no
  const res = await apiAddPatient(payload)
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

// log / notify 由后端事务统一写入，保留占位兼容旧 import。
export function log() {}
export function notify() {}

export default {
  state, resetFlow, initAuth, register, login, logout, changePassword, resetPassword,
  bootstrap, refresh,
  currentPatient, bookAppointment, payAppointment, cancelAppointment, addPatient, updatePatient,
  canSetSelf, markMessageRead, markAllRead, log, notify
}
