import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const proxy = { "/api": "http://127.0.0.1:8000", "/docs": "http://127.0.0.1:8000",
  "/openapi.json": "http://127.0.0.1:8000" }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy },
  build: {
    rolldownOptions: {
      output: { codeSplitting: { groups: [
        { name: "react", test: /node_modules[\\/]react(?:-dom)?[\\/]/ },
        { name: "renderer", test: /node_modules[\\/]zrender[\\/]/ },
      ] } },
    },
  },
})
