import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The engine (tools/engine.py, port 8766) serves the built app; in dev, vite proxies the API to it.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8766', '/f': 'http://127.0.0.1:8766' } },
  build: { outDir: 'dist', emptyOutDir: true, chunkSizeWarningLimit: 900 },
})
