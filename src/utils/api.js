/**
 * utils/api.js —— 后端 FastAPI 访问层（带 JWT 鉴权）
 * - token 存在 uni storage，key = zju1-token
 * - 每个请求自动带 Authorization: Bearer <token>
 * - 收到 401 清 token 并跳转登录页
 */
import { onUnauthorized } from './auth-store'

// API 基地址：按平台条件编译
// - H5：走相对路径 /api，由 Vite dev server 代理 / 线上同域名直接命中
// - App（Android/iOS）：统一使用线上分享域名的后端，并自动携带 sharecode
//   （分享网关必须校验 sharecode，否则返回 403）。
const REMOTE_BASE = 'https://bookslot-registration.app.workbuddy.host'
const SHARE_CODE = '5NR2R3WYRP'
const SERVER_KEY = 'bookslot-server'

export function getServerBase() {
  // #ifdef APP-PLUS
  return REMOTE_BASE
  // #endif
  // #ifndef APP-PLUS
  return ''
  // #endif
}

export function setServerBase(url) {
  // App 端已统一为线上后端地址，保留空实现兼容旧调用
  try { uni.setStorageSync(SERVER_KEY, url || '') } catch (e) {}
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
  // App 端：BASE_URL 为空，用统一服务器地址 + /api；H5：相对 /api
  const base = BASE_URL || (getServerBase() ? getServerBase() + '/api' : '')
  let url = base + path
  const params = []
  if (query) {
    Object.keys(query)
      .filter(k => query[k] !== undefined && query[k] !== null && query[k] !== '')
      .forEach(k => params.push(encodeURIComponent(k) + '=' + encodeURIComponent(query[k])))
  }
  // 线上分享网关要求 sharecode（H5 本地开发后端会忽略此参数）
  if (SHARE_CODE) params.push('sharecode=' + encodeURIComponent(SHARE_CODE))
  const token = auth ? getToken() : ''
  // 线上网关会剥离 Authorization 头：同时经 query 传递 token 兜底
  if (token) params.push('token=' + encodeURIComponent(token))
  if (params.length) url += (url.includes('?') ? '&' : '?') + params.join('&')
  // App 端未配置服务器地址时，给出可操作的提示而不是笼统的网络错误
  if (!base) {
    const err = new Error('未配置后端服务器地址')
    err.code = 'NO_SERVER'
    return Promise.reject(err)
  }
  const header = { 'Content-Type': 'application/json' }
  if (token) {
    header.Authorization = 'Bearer ' + token
    header['X-Auth-Token'] = token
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
