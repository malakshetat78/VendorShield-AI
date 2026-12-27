import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser only talks to this origin. /api is passed on to FastAPI, so the session cookie stays first-party.
const api = { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } };

// The same policy as deploy/aws/nginx.conf, so "npm run preview" shows a violation before production does.
const csp = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-src blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, strictPort: true, proxy: api },
  preview: { port: 5173, strictPort: true, proxy: api, headers: { "Content-Security-Policy": csp } },
  build: { assetsInlineLimit: 0, chunkSizeWarningLimit: 900 },
});
