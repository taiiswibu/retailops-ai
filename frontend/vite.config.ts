import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const apiTarget = process.env.RETAILOPS_API_TARGET || "http://127.0.0.1:8000"
const proxy = { "/api": apiTarget, "/docs": apiTarget, "/openapi.json": apiTarget }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, allowedHosts: ["host.docker.internal"], proxy },
  build: {
    rolldownOptions: {
      output: { codeSplitting: { groups: [
        { name: "react", test: /node_modules[\\/]react(?:-dom)?[\\/]/ },
        { name: "renderer", test: /node_modules[\\/]zrender[\\/]/ },
      ] } },
    },
  },
})
