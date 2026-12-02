/**
 * auth-store.js —— 鉴权状态与 401 回调（避免 api.js 与 store 循环依赖）。
 * api.js 收到 401 时调用 onUnauthorized()，由 store 注册具体跳转逻辑。
 */
let unauthorizedHandler = null

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = typeof fn === 'function' ? fn : null
}

export function onUnauthorized() {
  if (unauthorizedHandler) {
    try { unauthorizedHandler() } catch (e) { console.warn('[auth] onUnauthorized handler error', e) }
  }
}

export default { setUnauthorizedHandler, onUnauthorized }
