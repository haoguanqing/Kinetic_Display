import { defineConfig } from "vite";

export default defineConfig({
  // In development, the page comes from Vite and the WebSocket goes to the Python server.
  server: { proxy: { "/ws": { target: "ws://127.0.0.1:8765", ws: true } } },
  // Three.js's WebGL renderer alone is over 500 kB minified, so Vite's default warning would fire on every build.
  build: { chunkSizeWarningLimit: 1000 },
});
