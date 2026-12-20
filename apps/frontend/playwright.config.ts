import { defineConfig } from "@playwright/test";

export default defineConfig({
  timeout: 90000,
  expect: { timeout: 55000 },
  use: {
    baseURL: process.env.PRPRDK_TEST_ORIGIN || "http://127.0.0.1:8000",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
});
