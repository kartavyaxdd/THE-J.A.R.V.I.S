import { defineConfig } from 'vite'
import path from 'path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
  assetsInclude: ['**/*.svg', '**/*.csv'],
  server: {
    port: 5173,
    proxy: {
      '/auth':    { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health':  { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/settings':{ target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/reminders':{ target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/chat':    { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/agent':   { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/voice':   { target: 'http://127.0.0.1:8000', changeOrigin: true, ws: true },
      '/soul':    { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/goals':   { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/stats':   { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/tts':     { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/verify':  { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/memory':  { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/reasoning':{ target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/vision':  { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/ingest':  { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/automation':{ target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/notify':  { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
})
