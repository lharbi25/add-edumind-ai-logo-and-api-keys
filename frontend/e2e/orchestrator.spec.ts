import { test, expect } from '@playwright/test';

const ADMIN = {
  email: 'admin@edumind.demo',
  password: 'demo-admin-48',
};

/**
 * A unique slot far in the future so the scenario stays repeatable: each run
 * books a different window, so no leftover booking can make the next run
 * fail with a conflict.
 */
function uniqueSlot(): { date: string; time: string } {
  const offsetMinutes = Math.floor(Math.random() * 60 * 24 * 30);
  const start = new Date(Date.now() + 400 * 24 * 3600 * 1000 + offsetMinutes * 60 * 1000);
  const date = start.toISOString().slice(0, 10);
  const time = start.toISOString().slice(11, 16);
  return { date, time };
}

test.describe('Orchestrator', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', ADMIN.email);
    await page.fill('input[type="password"]', ADMIN.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/admin');
  });

  test('builds, approves and executes a plan', async ({ page }) => {
    const slot = uniqueSlot();

    await page.goto('/orchestrator');
    await expect(page.locator('h1')).toContainText('Orchestrateur');

    await page.fill('textarea[formcontrolname="text"]', "Organise l'examen de manipulation de données pour 30 étudiants.");
    await page.fill('input[formcontrolname="date"]', slot.date);
    await page.fill('input[formcontrolname="start_time"]', slot.time);
    await page.fill('input[formcontrolname="duration_min"]', '60');
    await page.fill('input[formcontrolname="student_count"]', '30');
    await page.fill('input[formcontrolname="course_id"]', 'DB201');
    await page.uncheck('input[formcontrolname="camera_required"]');

    await page.click('button:has-text("Construire le plan")');

    // The plan is visible with its ordered steps.
    const steps = page.locator('[data-testid="plan-steps"] > div');
    await expect(steps.first()).toBeVisible();
    expect(await steps.count()).toBeGreaterThanOrEqual(3);
    await expect(page.locator('[data-testid="plan-steps"]')).toContainText('room_agent');
    await expect(page.locator('[data-testid="plan-steps"]')).toContainText('select_rooms');
    await expect(page.locator('[data-testid="plan-status"]')).toContainText('awaiting_approval');

    // The execution trace is displayed.
    await expect(page.locator('[data-testid="plan-trace"]')).toContainText('plan_created');

    // A human decision is required before anything is written.
    await page.fill('input[placeholder*="Décision"]', 'Plan validé pour la démonstration');
    await page.click('[data-testid="approve-button"]');
    await expect(page.locator('[data-testid="plan-status"]')).toContainText('approved');

    await page.click('[data-testid="execute-button"]');
    await expect(page.locator('[data-testid="plan-status"]')).toContainText('completed');
    await expect(page.locator('[data-testid="plan-steps"]')).toContainText('book_rooms');
    await expect(page.locator('[data-testid="plan-steps"]')).toContainText('apply_allocation');
  });

  test('refusing a plan blocks every write step', async ({ page }) => {
    await page.goto('/orchestrator');
    await page.fill('textarea[formcontrolname="text"]', "Organise l'examen de manipulation de données pour 30 étudiants.");
    await page.click('button:has-text("Construire le plan")');

    await expect(page.locator('[data-testid="plan-status"]')).toContainText('awaiting_approval');
    await page.click('[data-testid="reject-button"]');

    await expect(page.locator('[data-testid="plan-status"]')).toContainText('rejected');
    await expect(page.locator('[data-testid="plan-steps"]')).toContainText('rejected');
    await expect(page.locator('[data-testid="execute-button"]')).toHaveCount(0);
  });

  test('plan history lists past plans and reopens one with its trace', async ({ page }) => {
    await page.goto('/orchestrator');
    await expect(page.locator('h1')).toContainText('Orchestrateur');

    // Build a fresh plan so the history is never empty.
    const slot = uniqueSlot();
    await page.fill('textarea[formcontrolname="text"]', "Organise l'examen d'algorithmique pour 20 étudiants.");
    await page.fill('input[formcontrolname="date"]', slot.date);
    await page.fill('input[formcontrolname="start_time"]', slot.time);
    await page.fill('input[formcontrolname="duration_min"]', '60');
    await page.fill('input[formcontrolname="student_count"]', '20');
    await page.fill('input[formcontrolname="course_id"]', 'ALG301');
    await page.click('button:has-text("Construire le plan")');
    await expect(page.locator('[data-testid="plan-steps"] > div').first()).toBeVisible();

    // The history section lists plans and can reopen one.
    const history = page.locator('[data-testid="plan-history"]');
    await expect(history).toBeVisible();
    await expect(history.locator('tbody tr').first()).toBeVisible({ timeout: 15000 });
    await history.locator('tbody tr').first().locator('button:has-text("Ouvrir")').click();
    await expect(page.locator('[data-testid="plan"]')).toBeVisible();
    await expect(page.locator('[data-testid="plan-trace"]')).toBeVisible();
  });
});
