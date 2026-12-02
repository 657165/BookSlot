/**
 * utils/api.js —— 后端 FastAPI 访问层
 * 所有写操作走 REST 端点；bootstrap 用于一次性同步 12 张业务表到前端缓存。
 */

// H5 本地预览走 8000；打包小程序时改成实际部署的域名。
const BASE_URL = 'http://127.0.0.1:8000'

function request(path, options = {}) {
  const { method = 'GET', data, query } = options
  let url = BASE_URL + path
  if (query) {
    const qs = Object.keys(query)
      .filter(k => query[k] !== undefined && query[k] !== null && query[k] !== '')
      .map(k => encodeURIComponent(k) + '=' + encodeURIComponent(query[k]))
      .join('&')
    if (qs) url += '?' + qs
  }
  return new Promise((resolve, reject) => {
    uni.request({
      url,
      method,
      data,
      header: { 'Content-Type': 'application/json' },
      success(res) {
        const status = res.statusCode
        if (status >= 200 && status < 300) {
          resolve(res.data)
        } else {
          // 后端 409 的 detail 是 {code, message}
          const detail = res.data && res.data.detail
          const err = new Error(
            (detail && detail.message) || (typeof detail === 'string' ? detail : '') || '请求失败'
          )
          err.code = (detail && detail.code) || 'HTTP_' + status
          err.status = status
          reject(err)
        }
      },
      fail(err) {
        const e = new Error('无法连接后端服务，请确认已启动 start-dev.bat（端口 8000）')
        e.code = 'NETWORK'
        e.cause = err
        reject(e)
      }
    })
  })
}

export function fetchBootstrap() {
  return request('/bootstrap')
}

export function apiBookAppointment(payload) {
  return request('/appointments', { method: 'POST', data: payload })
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
  fetchBootstrap, apiBookAppointment, apiCancelAppointment, apiAddPatient,
  apiUpdatePatient, apiMarkMessageRead, apiMarkAllRead, apiResetDemo
}
