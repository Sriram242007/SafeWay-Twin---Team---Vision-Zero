import { resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'

// The dev server proxies /api to the FastAPI backend so the browser talks to one origin.
// Set VITE_API_PROXY_TARGET in frontend/.env.local to point somewhere other than :8000.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // One switch for both halves of the app: SAFEWAY_REQUIRE_LOGIN in the project's root .env.
  const requireLogin = /^(1|true|yes)$/i.test(loadEnv(mode, resolve(process.cwd(), '..'), 'SAFEWAY_').SAFEWAY_REQUIRE_LOGIN || '')
  const proxy = {
    '/api': {
      target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000',
      changeOrigin: true,
    },
  }

  return {
    plugins: [react(), tailwindcss()],
    define: { 'import.meta.env.REQUIRE_LOGIN': JSON.stringify(requireLogin) },
    server: { port: 5173, proxy },
    preview: { port: 4173, proxy },
    test: {
      environment: 'node',
      include: ['src/**/*.test.js'],
    },
  }
})
