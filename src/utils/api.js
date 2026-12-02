/**
 * utils/api.js —— 后端 FastAPI 访问层（带 JWT 鉴权）
 * - token 存在 uni storage，key = zju1-token
 * - 每个请求自动带 Authorization: Bearer <token>
 * - 收到 401 清 token 并跳转登录页
 */
import { onUnauthorized } from './auth-store'

const BASE_URL = '/api'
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
  let url = BASE_URL + path
  if (query) {
    const qs = Object.keys(query)
      .filter(k => query[k] !== undefined && query[k] !== null && query[k] !== '')
      .map(k => encodeURIComponent(k) + '=' + encodeURIComponent(query[k]))
      .join('&')
    if (qs) url += '?' + qs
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
  apiRegister, apiLogin, apiMe, apiLogout, apiChangePassword, apiResetPassword,
  fetchBootstrap, apiBookAppointment, apiPayAppointment, apiCancelAppointment, apiAddPatient,
  apiUpdatePatient, apiMarkMessageRead, apiMarkAllRead, apiResetDemo
}
