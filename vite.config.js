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

// 文件监听排除规则（必读）：
//   编辑器/Agent 保存文件时常走「原子写」——先在项目内建一个
//   `.HANDOFF.md.<pid>.<uuid>.tmpdir/` 临时目录写副本，再 rename 覆盖目标。
//   Vite(chokidar) 会去 watch 这个临时目录里的文件，等目录被删掉或句柄仍被占用时，
//   FSWatcher 抛出 EBUSY: resource busy or locked 并直接杀死 dev server（端口 5000 消失）。
//   因此必须把这类临时目录、纯文档、后端目录与日志排除出 watch 范围。
const watchIgnored = [
  '**/.*.tmpdir/**', // 原子写临时目录（本次崩溃根因）
  '**/.*.tmp/**',
  '**/*.tmp',
  '**/logs/**',
  '**/backend/**', // 后端代码不归 Vite 热更，且 .venv 内文件极多
  '**/dist/**',
  '**/unpackage/**',
  '**/*.md' // 交接文档频繁改动，与前端构建无关
]

export default defineConfig({
  plugins: [uni()],
  server: {
    host: '0.0.0.0',
    port: 5000,
    strictPort: true,
    proxy: proxyConfig,
    watch: { ignored: watchIgnored }
  },
  preview: {
    host: '0.0.0.0',
    port: 5000,
    strictPort: true,
    proxy: proxyConfig
  }
})
