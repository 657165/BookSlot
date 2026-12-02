<script>
import store from './store'

export default {
  onLaunch() {
    // 应用启动时从 FastAPI 拉取全部业务表到 reactive 缓存。
    // 页面 computed 读的是同一份 reactive 数组，数据到达后自动刷新，
    // 因此这里不阻塞首屏渲染；网络失败时 store.state.error 会记录原因。
    store.bootstrap()
  }
}
</script>

<style>
/* 全局样式在 uni.scss 与页面 scoped 中定义 */
</style>
