import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// 前后端同域：前端只请求相对路径 /api/**，由 Vite dev server 转发到后端 FastAPI(8000)，
// 浏览器侧是同源请求，因此不存在 CORS 跨域问题。
//
// 监听地址说明：
//   host: '0.0.0.0' → 局域网内其他设备（手机/同学电脑）可通过本机 IP 访问前端
//   proxy.target 仍指向 127.0.0.1:8000 → 代理发生在 Vite 进程内部，走后端回环即可，
//   不必改成 0.0.0.0（那样反而绕远且可能受防火墙影响）
const proxyConfig = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: path => path.replace(/^\/api/, '')
  }
}

export default defineConfig({
  plugins: [uni()],
  server: {
    host: '0.0.0.0',
    port: 5000,
    strictPort: true,
    proxy: proxyConfig
  },
  preview: {
    host: '0.0.0.0',
    port: 5000,
    strictPort: true,
    proxy: proxyConfig
  }
})
