import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// 模拟生产环境：前后端同域。
// 前端只请求相对路径 /api/**，由 Vite dev server 转发到后端 FastAPI(8000)，
// 浏览器侧是同源请求，因此不存在 CORS 跨域问题。
export default defineConfig({
  plugins: [uni()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: path => path.replace(/^\/api/, '')
      }
    }
  },
  preview: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: path => path.replace(/^\/api/, '')
      }
    }
  }
})
