import react from "@vitejs/plugin-react";
import path from "path";
import { defineConfig } from "vite";

const sds = (dir: string) => path.resolve(__dirname, "src/sds", dir);

// The SDS components import each other through these aliases; they are kept as in the
// upstream repo (github.com/figma/sds) so the vendored files stay unmodified.
export default defineConfig({
  base: "./",
  plugins: [react()],
  resolve: {
    alias: {
      hooks: sds("hooks"),
      icons: sds("icons"),
      layout: sds("layout"),
      primitives: sds("primitives"),
      utils: sds("utils"),
    },
  },
  build: {
    // Served by the pywebview shell from the Python package, so Node is not needed to run.
    outDir: path.resolve(__dirname, "../../src/agentware/ui/static"),
    emptyOutDir: true,
    chunkSizeWarningLimit: 1500,
  },
  server: { port: 5173, host: "127.0.0.1" },
});
