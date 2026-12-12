/* Capture the orchestrator plan viewer for the demo report. */
const { chromium } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const OUT = path.join(__dirname, '..', 'gui-test-screenshots');

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });

  await page.goto('http://localhost:4200/login');
  await page.fill('input[type="email"]', 'admin@edumind.demo');
  await page.fill('input[type="password"]', 'demo-admin-48');
  await page.click('button[type="submit"]');
  await page.waitForURL('**/admin');

  await page.goto('http://localhost:4200/orchestrator');
  await page.waitForSelector('h1');
  await page.screenshot({ path: path.join(OUT, 'orchestrator-1-request.png'), fullPage: true });

  await page.click('button:has-text("Construire le plan")');
  await page.waitForSelector('[data-testid="plan-steps"]');
  await page.screenshot({ path: path.join(OUT, 'orchestrator-2-plan.png'), fullPage: true });

  await page.click('[data-testid="approve-button"]');
  await page.waitForSelector('[data-testid="execute-button"]');
  await page.screenshot({ path: path.join(OUT, 'orchestrator-3-approved.png'), fullPage: true });

  await page.click('[data-testid="execute-button"]');
  await page.waitForFunction(
    () => document.querySelector('[data-testid="plan-status"]').textContent.includes('completed'),
    undefined,
    { timeout: 30000 }
  );
  await page.screenshot({ path: path.join(OUT, 'orchestrator-4-completed.png'), fullPage: true });

  await browser.close();
  console.log('screenshots written to', OUT);
})();
