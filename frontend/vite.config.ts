import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Static single-page site: `npm run build` outputs dist/, which Vercel serves as-is.
export default defineConfig({
  plugins: [react(), tailwindcss()],
});
