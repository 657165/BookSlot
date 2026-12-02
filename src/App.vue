<script>
import store from './store'

export default {
  onLaunch() {
    // 启动先校验 token：有效则自动拉业务数据，无效则由登录页接管。
    // App.onLaunch 早于页面渲染，未登录时首屏是登录页，不会看到空数据。
    store.initAuth()
  }
}
</script>

<style>
/* 全局样式在 uni.scss 与页面 scoped 中定义 */
</style>
