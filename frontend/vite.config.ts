/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = `http://127.0.0.1:${process.env.API_PORT ?? 8000}`;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Same origin as the API, so the session cookie can stay SameSite=Strict.
  server: { proxy: { "/api": api } },
  test: { environment: "jsdom", setupFiles: "./test/setup.ts", include: ["test/**/*.test.tsx"] },
});
