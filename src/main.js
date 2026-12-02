import { createSSRApp } from 'vue'
import App from './App.vue'
import store from './store'

export function createApp() {
  // 数据源在 App.vue 的 onLaunch 中由 store.bootstrap() 从后端加载。
  const app = createSSRApp(App)
  app.use(store)
  return { app }
}
