import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
const python =
  process.platform === "win32"
    ? "..\\.venv\\Scripts\\python.exe"
    : "../.venv/bin/python";
const chrome =
  process.env.PLAYWRIGHT_CHROME_EXECUTABLE ||
  [
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  ].find(existsSync);
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: "http://127.0.0.1:5187",
    viewport: { width: 1440, height: 960 },
    launchOptions: { executablePath: chrome },
    screenshot: "only-on-failure",
  },
  webServer: {
    command: python + " ../scripts/test_server.py",
    url: "http://127.0.0.1:5187/api/health",
    timeout: 60000,
    reuseExistingServer: false,
  },
});
