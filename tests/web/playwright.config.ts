import { defineConfig } from "@playwright/test";

// Screen tests (S07 T06): the built app (vite preview of src/agentware/ui/static) with the
// fake bridge (?fake), at the compact window size, in light and dark. Uses the Microsoft
// Edge that ships with Windows, so no browser download is needed.
export default defineConfig({
  testDir: ".",
  fullyParallel: true,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:4173",
    channel: "msedge",
    viewport: { width: 400, height: 680 },
  },
  projects: [
    { name: "light", use: { colorScheme: "light" } },
    { name: "dark", use: { colorScheme: "dark" } },
  ],
  webServer: {
    command: "npm --prefix ../../src/ui/web run preview -- --host 127.0.0.1 --port 4173 --strictPort",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
