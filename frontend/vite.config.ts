import {defineConfig, loadEnv} from 'vite'
import {fileURLToPath} from 'node:url'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig(({mode}) => {
  const envDir = fileURLToPath(new URL('../', import.meta.url))
  const proxy = { '/api': process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000' }
  return {
    plugins: [react(), tailwind()],
    envDir,
    define: {'import.meta.env.VITE_API_BASE_URL': JSON.stringify(
      process.env.VITE_API_BASE_URL ?? loadEnv(mode, envDir).VITE_API_BASE_URL ?? '',
    )},
    server: {proxy}, preview: {proxy},
    build: {rollupOptions: {output: {manualChunks: {maplibre: ['maplibre-gl']}}}, chunkSizeWarningLimit: 1100},
  }
})
