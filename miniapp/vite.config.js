import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// 本工程采用平铺结构（pages.json / manifest.json / App.vue 在根目录），
// 通过 package.json 脚本里的 UNI_INPUT_DIR=. 告诉 uni 插件输入目录。
export default defineConfig({
  plugins: [uni()],
  server: {
    port: 5174,
    // H5 调试时把 /api 代理到本地后端，避免跨域；小程序端走 utils/config.js 的 baseURL
    proxy: { '/api': 'http://localhost:8000' }
  }
})
