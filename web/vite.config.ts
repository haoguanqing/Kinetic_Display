import { defineConfig } from "vite";

export default defineConfig({
  // Three.js's WebGL renderer alone is over 500 kB minified, so Vite's default warning would fire on every build.
  build: { chunkSizeWarningLimit: 1000 },
});
