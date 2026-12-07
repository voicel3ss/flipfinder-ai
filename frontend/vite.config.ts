import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, "..", ""), ...process.env };
  return {
    envDir: "..",
    plugins: [react()],
    build: {
      rollupOptions: {
        output: {
          manualChunks: { charts: ["recharts"] },
        },
      },
    },
    server: {
      host: "127.0.0.1",
      port: Number(env.UI_PORT || 5173),
      strictPort: true,
      proxy: {
        "/api": {
          target: "http://127.0.0.1:" + Number(env.API_PORT || 8000),
          changeOrigin: true,
        },
      },
    },
  };
});
