import { test, expect } from '@playwright/test';

const SUPERVISOR = { email: 'supervisor@edumind.demo', password: 'demo-supervisor-48' };
const TEACHER = { email: 'teacher@edumind.demo', password: 'demo-teacher-48' };

test.describe('Supervisor analytics (M3)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', SUPERVISOR.email);
    await page.fill('input[type="password"]', SUPERVISOR.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/supervisor');
  });

  test('overview shows real institution aggregates', async ({ page }) => {
    const overview = page.locator('[data-testid="overview"]');
    await expect(overview).toBeVisible();
    await expect(overview).toContainText('étudiants');
    await expect(overview.locator('h2').first()).not.toContainText('0');
  });

  test('course analytics indicators are explained and advisory', async ({ page }) => {
    const section = page.locator('[data-testid="course-analytics"]');
    await expect(section).toBeVisible();
    // Indicators, when present, carry an explanation
    const indicators = section.locator('.border.rounded.p-3');
    const count = await indicators.count();
    if (count > 0) {
      await expect(indicators.first()).toContainText(/%|tentative|étudiant/);
    }
    // Support suggestion is always rendered
    await expect(section.locator('.bg-blue-50').first()).toContainText(/Accompagnement|aucun signal|Aucun/);
  });

  test('support list is advisory with reasons', async ({ page }) => {
    const list = page.locator('[data-testid="support-list"]');
    await expect(list).toBeVisible();
    const items = list.locator('.border.rounded.p-3');
    const count = await items.count();
    if (count > 0) {
      await expect(items.first()).toContainText('Maîtrise moyenne');
      await expect(items.first()).toContainText(/tendance : (improving|declining|stable)/);
    } else {
      await expect(list).toContainText(/Aucun|cohorte/);
    }
  });

  test('course comparison table lists courses', async ({ page }) => {
    const comparison = page.locator('[data-testid="comparison"]');
    await expect(comparison).toBeVisible();
    await expect(comparison).toContainText('DB201');
  });

  test('teacher cannot access the supervisor dashboard', async ({ page }) => {
    await page.getByRole('button', { name: 'Déconnexion' }).click();
    await page.fill('input[type="email"]', TEACHER.email);
    await page.fill('input[type="password"]', TEACHER.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/teacher');

    await page.goto('/supervisor');
    await expect(page).not.toHaveURL(/\/supervisor/);
  });
});
