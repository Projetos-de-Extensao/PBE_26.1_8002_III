import { defineConfig, devices } from "@playwright/test";

/**
 * Testes de ponta a ponta (E2E) dos fluxos principais.
 *
 * Pré-requisitos: API em http://localhost:8000 com o banco populado pelo `seed.py`
 * e o front rodando (`npm run dev`). Veja o README.
 *
 * - E2E_BASE_URL: endereço do front (padrão http://127.0.0.1:5173)
 * - PW_CHANNEL: navegador já instalado na máquina ("msedge" ou "chrome"); sem ele,
 *   usa o Chromium do Playwright (`npx playwright install chromium`).
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  timeout: 30_000,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:5173",
    trace: "retain-on-failure",
    locale: "pt-BR",
  },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL || undefined },
      testIgnore: /celular\.spec\.ts/,
    },
    {
      name: "celular",
      use: { ...devices["Pixel 7"], channel: process.env.PW_CHANNEL || undefined },
      testMatch: /celular\.spec\.ts/,
    },
  ],
});
