/**
 * utils/api.js —— 后端 FastAPI 访问层（带 JWT 鉴权）
 * - token 存在 uni storage，key = zju1-token
 * - 每个请求自动带 Authorization: Bearer <token>
 * - 收到 401 清 token 并跳转登录页
 */
import { onUnauthorized } from './auth-store'

// API 基地址：按平台条件编译
// - H5：走相对路径 /api，由 Vite dev server 代理到后端（同源，无 CORS）
// - App（Android/iOS）：没有 Vite 代理，必须用绝对地址。
//   为了避免把某台机器的局域网 IP 写死进代码，App 端地址在运行时从本地存储读取，
//   首次由登录页引导用户填写（见 pages/login 的「服务器地址」设置）。
//   若未设置，则退回到同机调试地址，方便开发。
const SERVER_KEY = 'bookslot-server'

export function getServerBase() {
  try {
    const saved = uni.getStorageSync(SERVER_KEY)
    if (saved) return String(saved).replace(/\/+$/, '')
  } catch (e) {}
  // #ifdef APP-PLUS
  return ''
  // #endif
  // #ifndef APP-PLUS
  return ''
  // #endif
}

export function setServerBase(url) {
  try { uni.setStorageSync(SERVER_KEY, (url || '').replace(/\/+$/, '')) } catch (e) {}
}

// #ifdef APP-PLUS
// App：BASE_URL 在请求时动态拼装（见 request()），此处占位
const BASE_URL = ''
// #endif
// #ifndef APP-PLUS
const BASE_URL = '/api'
// #endif

const TOKEN_KEY = 'zju1-token'

export function getToken() {
  try { return uni.getStorageSync(TOKEN_KEY) || '' } catch (e) { return '' }
}
export function setToken(token) {
  try { uni.setStorageSync(TOKEN_KEY, token || '') } catch (e) {}
}
export function clearToken() {
  try { uni.removeStorageSync(TOKEN_KEY) } catch (e) {}
}

function request(path, options = {}) {
  const { method = 'GET', data, query, auth = true } = options
  // App 端：BASE_URL 为空，用运行时配置的服务器地址 + /api
  const base = BASE_URL || (getServerBase() ? getServerBase() + '/api' : '')
  let url = base + path
  if (query) {
    const qs = Object.keys(query)
      .filter(k => query[k] !== undefined && query[k] !== null && query[k] !== '')
      .map(k => encodeURIComponent(k) + '=' + encodeURIComponent(query[k]))
      .join('&')
    if (qs) url += '?' + qs
  }
  // App 端未配置服务器地址时，给出可操作的提示而不是笼统的网络错误
  if (!base) {
    const err = new Error('请先在登录页设置服务器地址（如 http://192.168.1.10:5000）')
    err.code = 'NO_SERVER'
    return Promise.reject(err)
  }
  const header = { 'Content-Type': 'application/json' }
  if (auth) {
    const token = getToken()
    if (token) header.Authorization = 'Bearer ' + token
  }
  return new Promise((resolve, reject) => {
    uni.request({
      url,
      method,
      data,
      header,
      success(res) {
        const status = res.statusCode
        if (status >= 200 && status < 300) {
          resolve(res.data)
        } else {
          const detail = res.data && res.data.detail
          const code = (detail && detail.code) || 'HTTP_' + status
          const message = (detail && detail.message) ||
            (typeof detail === 'string' ? detail : '') || '请求失败'
          if (status === 401) {
            clearToken()
            onUnauthorized()
          }
          const err = new Error(message)
          err.code = code
          err.status = status
          reject(err)
        }
      },
      fail(err) {
        const e = new Error('无法连接后端服务，请确认已启动 start-dev.bat（后端端口 8000）')
        e.code = 'NETWORK'
        e.cause = err
        reject(e)
      }
    })
  })
}

// ---------------------------------------------------------------- 认证
export function apiRegister(payload) {
  return request('/auth/register', {
    method: 'POST', auth: false,
    data: {
      account_no: payload.accountNo, password: payload.password,
      patient_name: payload.patientName, id_card_no: payload.idCardNo
    }
  })
}
export function apiLogin(accountNo, password) {
  return request('/auth/login', {
    method: 'POST', auth: false,
    data: { account_no: accountNo, password }
  })
}
export function apiMe() {
  return request('/auth/me')
}
export function apiLogout() {
  return request('/auth/logout', { method: 'POST' })
}
export function apiChangePassword(oldPassword, newPassword) {
  return request('/auth/change-password', {
    method: 'POST',
    data: { old_password: oldPassword, new_password: newPassword }
  })
}
export function apiResetPassword(accountNo, idCardNo, newPassword) {
  return request('/auth/reset-password', {
    method: 'POST', auth: false,
    data: { account_no: accountNo, id_card_no: idCardNo, new_password: newPassword }
  })
}

// ---------------------------------------------------------------- 业务
export function fetchBootstrap() {
  return request('/bootstrap')
}
export function apiBookAppointment(payload) {
  return request('/appointments', { method: 'POST', data: payload })
}
export function apiPayAppointment(appointmentId, payChannel) {
  return request(`/appointments/${encodeURIComponent(appointmentId)}/pay`, {
    method: 'POST', data: { pay_channel: payChannel }
  })
}
export function apiCancelAppointment(appointmentId, reason) {
  return request(`/appointments/${encodeURIComponent(appointmentId)}/cancel`, {
    method: 'POST', data: { reason: reason || '' }
  })
}
export function apiAddPatient(payload) {
  return request('/patients', { method: 'POST', data: payload })
}
export function apiUpdatePatient(patientId, payload) {
  return request(`/patients/${encodeURIComponent(patientId)}`, { method: 'PUT', data: payload })
}
export function apiMarkMessageRead(msgId) {
  return request(`/notifications/${encodeURIComponent(msgId)}/read`, {
    method: 'POST', data: { read_flag: '1' }
  })
}
export function apiMarkAllRead(patientId) {
  return request('/notifications/read-all', { method: 'POST', query: { patient_id: patientId } })
}
export function apiResetDemo() {
  return request('/reset-demo', { method: 'POST' })
}

export default {
  getToken, setToken, clearToken,
  getServerBase, setServerBase,
  apiRegister, apiLogin, apiMe, apiLogout, apiChangePassword, apiResetPassword,
  fetchBootstrap, apiBookAppointment, apiPayAppointment, apiCancelAppointment, apiAddPatient,
  apiUpdatePatient, apiMarkMessageRead, apiMarkAllRead, apiResetDemo
}
