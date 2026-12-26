import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
const target = process.env.STUDIO_API_TARGET || "http://127.0.0.1:8310";
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: "react",
              test: /node_modules\/(react|react-dom|scheduler)\//,
            },
          ],
        },
      },
    },
  },
  resolve: {
    alias: Object.fromEntries(
      ["ui", "core", "components", "types", "api", "utils"].map((k) => [
        "@studio/" + k,
        path.resolve("packages", k, "src"),
      ]),
    ),
  },
  server: {
    port: 4310,
    host: "127.0.0.1",
    strictPort: true,
    proxy: { "/api": target, "/media": target },
    fs: { deny: [".env", "**/.env.*", "*.crt", "*.pem", "**/.git/**"] },
  },
});
