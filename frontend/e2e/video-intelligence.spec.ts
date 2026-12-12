import { test, expect } from '@playwright/test';

const TEACHER = { email: 'teacher@edumind.demo', password: 'demo-teacher-48' };

test.describe('Video intelligence (M4)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', TEACHER.email);
    await page.fill('input[type="password"]', TEACHER.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/teacher');
  });

  test('video panel renders with upload input and ethical notice', async ({ page }) => {
    await page.goto('/proctoring');
    const panel = page.locator('[data-testid="video-panel"]');
    await expect(panel).toBeVisible();
    await expect(panel).toContainText('indicateurs non biométriques');
    await expect(panel.locator('[data-testid="video-upload-input"]')).toBeAttached();
  });
});
