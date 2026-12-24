import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// /api 요청은 백엔드(8010)로 넘긴다. 배포에서는 Nginx 가 같은 역할을 한다.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': { target: 'http://127.0.0.1:8010', rewrite: (p) => p.replace(/^\/api/, '') } },
  },
})
