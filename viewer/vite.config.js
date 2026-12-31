import { defineConfig } from 'vite';

// The only place the hosting path is set. GitHub Pages serves this repo at /ls6/.
export default defineConfig({
  root: import.meta.dirname,
  base: process.env.BASE_PATH ?? '/ls6/',
  build: { outDir: '../dist/site', emptyOutDir: true, chunkSizeWarningLimit: 900 },
});
