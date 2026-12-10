import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// O build sai dentro do pacote Python, que o serve; o dev proxia /api para o servidor dev.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, 'src') },
  },
  build: {
    outDir: '../src/mediatagger/static',
    emptyOutDir: true,
    // O app carrega os arquivos do disco local: o tamanho do pacote não pesa.
    chunkSizeWarningLimit: 1000,
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      // changeOrigin entrega o Host do servidor (127.0.0.1:8765), o único que o middleware aceita.
      '/api': { target: 'http://127.0.0.1:8765', changeOrigin: true },
    },
  },
})
