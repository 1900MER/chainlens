import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { viteSingleFile } from 'vite-plugin-singlefile'

export default defineConfig({
  // 单文件打包：把 JS/CSS 全部内联进 index.html。
  // 分享网关要求每个资源请求都带 sharecode，而 HTML 内的 <script src> 不带，
  // 手机浏览器无 cookie 时会被网关拦截返回"链接不完整"页面导致白屏/黑屏。
  // 内联后只有一次 HTML 请求（带 sharecode），彻底消除独立资源请求。
  plugins: [react(), viteSingleFile()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8001'
    }
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    cssCodeSplit: false,
    assetsInlineLimit: 100000000,
    rollupOptions: {
      output: {
        entryFileNames: 'assets/app.js',
        chunkFileNames: 'assets/[name].js',
        assetFileNames: 'assets/[name][extname]'
      }
    }
  }
})
