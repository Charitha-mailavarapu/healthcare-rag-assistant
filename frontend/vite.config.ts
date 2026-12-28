import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://localhost:8000" },
    // Google's sign-in button needs this when testing on http://localhost.
    headers: { "Referrer-Policy": "no-referrer-when-downgrade" },
  },
});
