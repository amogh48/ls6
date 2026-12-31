import { defineConfig, devices } from '@playwright/test';

const URL = 'http://localhost:4173/ls6/';

export default defineConfig({
  testDir: './tests',
  outputDir: '../test-results',
  fullyParallel: true,
  workers: 3,
  reporter: 'list',
  use: { baseURL: URL },
  // Vite allows one preview per project, so share the one from `npm run phone` if it is up.
  // Both serve dist/site from disk: run `npm run build` first.
  webServer: { command: 'npm run phone', cwd: '..', url: URL, reuseExistingServer: true },
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'iphone-webkit', use: { ...devices['iPhone 15'] } },
    { name: 'iphone-landscape', use: { ...devices['iPhone 15 landscape'] } },
  ],
});
