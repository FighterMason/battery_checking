import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发环境经 proxy 访问后端，前端代码不出现后端物理地址（架构 §1.4-5）
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
