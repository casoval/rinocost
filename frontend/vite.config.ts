import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// En desarrollo, todo lo que empiece con /api se reenvía a FastAPI (sin problemas de CORS).
export default defineConfig({
  plugins: [react()],
  // web-ifc (solo lo importa un Worker) y three (solo se carga al abrir el visor 3D): sin esto, en desarrollo Vite los descubre tarde y
  // recarga la página entera a mitad de lo que estés haciendo.
  optimizeDeps: { include: ['web-ifc', 'three', 'three/examples/jsm/controls/OrbitControls.js'] },
  build: {
    rollupOptions: {
      output: {
        // El «worker» del visor de PDF viene como .mjs. Muchos nginx no conocen esa extensión y la entregan como «application/octet-stream»;
        // el navegador se niega a cargar un módulo con ese tipo y el visor muestra «Setting up fake worker failed». Con extensión .js
        // el servidor la entrega bien en cualquier configuración. El contenido es el mismo.
        assetFileNames: (info) => {
          const nombre = info.names?.[0] ?? (info as { name?: string }).name ?? '';
          return nombre.endsWith('.mjs') ? 'assets/[name]-[hash].js' : 'assets/[name]-[hash][extname]';
        },
      },
    },
  },
  // Pruebas del extractor de IFC (corren en Node, sin navegador).
  test: { environment: 'node', include: ['src/**/*.test.{ts,tsx}'] },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        ws: true,  // la llamada de voz va por WebSocket
        rewrite: (ruta) => ruta.replace(/^\/api/, ''),
      },
    },
  },
});
