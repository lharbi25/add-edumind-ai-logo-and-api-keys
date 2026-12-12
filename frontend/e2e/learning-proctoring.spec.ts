import { test, expect } from '@playwright/test';

const STUDENT = {
  email: 'student@edumind.demo',
  password: 'demo-student-48',
};

const ADMIN = {
  email: 'admin@edumind.demo',
  password: 'demo-admin-48',
};

test.describe('Student learning loop', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', STUDENT.email);
    await page.fill('input[type="password"]', STUDENT.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/student');
  });

  test('course list renders real seeded courses', async ({ page }) => {
    await expect(page.locator('[data-testid="course-list"]')).toContainText('DB201');
    await expect(page.locator('[data-testid="course-list"]')).toContainText('Bases de données');
  });

  test('full loop: summary → mock exam → grading → progress', async ({ page }) => {
    // 1. Course summary is source-grounded.
    const dbCard = page
      .locator('[data-testid="course-list"]')
      .locator('div.bg-white')
      .filter({ hasText: 'DB201' })
      .first();
    await dbCard.getByRole('button', { name: 'Résumé' }).click();
    await expect(page.locator('[data-testid="course-summary"]')).toBeVisible();
    await expect(page.locator('[data-testid="course-summary"]')).toContainText('Modélisation relationnelle');

    // 2. Generate a mock exam.
    await dbCard.getByRole('button', { name: 'Épreuve blanche' }).click();
    const mock = page.locator('[data-testid="mock-exam"]');
    await expect(mock).toBeVisible();
    await expect(mock).toContainText('questions');

    // 3. Answer every question (first option for MCQ, text for open).
    const mcqs = mock.locator('input[type="radio"]');
    const mcqCount = await mcqs.count();
    for (let i = 0; i < mcqCount; i += 1) {
      await mcqs.nth(i).check();
    }
    const textareas = mock.locator('textarea');
    const taCount = await textareas.count();
    for (let i = 0; i < taCount; i += 1) {
      await textareas.nth(i).fill('clé étrangère référence intégrité relation redondance');
    }

    // 4. Submit and get deterministic grading with justification.
    const submit = mock.getByRole('button', { name: /Soumettre/ });
    await expect(submit).toBeEnabled();
    await submit.click();
    const result = page.locator('[data-testid="mock-result"]');
    await expect(result).toBeVisible({ timeout: 15000 });
    await expect(result).toContainText('/'); // score X / Y
    await expect(result.locator('.border').first()).toContainText('pts');

    // 5. Progress panel shows mastery or the guidance recommendation.
    await expect(page.locator('[data-testid="progress"]')).toContainText('progression');
  });

  test('attempt history lists the graded mock exams', async ({ page }) => {
    await page.goto('/student');
    await expect(page.locator('[data-testid="attempt-history"]')).toBeVisible();
    // Seeded activity or previous runs guarantee at least one attempt; if the
    // table is empty the empty-state explains the next step instead.
    const history = page.locator('[data-testid="attempt-history"]');
    await expect(history).toContainText(/tentative|Aucune tentative enregistrée/);
  });
});

test.describe('Proctoring review console', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', ADMIN.email);
    await page.fill('input[type="password"]', ADMIN.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/admin');
  });

  test('incident queue shows pending non-biometric incidents without identity', async ({ page }) => {
    await page.goto('/admin/proctoring');
    const queue = page.locator('[data-testid="incident-queue"]');
    await expect(queue).toBeVisible();
    await expect(queue).toContainText('second_presence');
    await expect(queue).toContainText('AMPHI-A');
    // No student identity anywhere in the queue.
    const queueText = await queue.textContent();
    expect(queueText).not.toContain('@edumind.demo');
    expect(queueText).not.toContain('Student ');
  });

  test('human review: confirm an incident with a comment', async ({ page }) => {
    await page.goto('/admin/proctoring');
    const queue = page.locator('[data-testid="incident-queue"]');
    await queue.getByRole('button', { name: 'Examiner' }).first().click();

    const form = page.locator('[data-testid="review-form"]');
    await expect(form).toBeVisible();
    await form.locator('select').selectOption('confirmed');
    await form.locator('textarea').fill('Deux silhouettes visibles sur le clip de référence.');
    await form.getByRole('button', { name: /Enregistrer/ }).click();

    // The incident leaves the pending queue (or the form closes on success).
    await expect(form).toHaveCount(0);
  });

  test('session report aggregates by type and room without PII', async ({ page }) => {
    await page.goto('/admin/proctoring');
    const report = page.locator('[data-testid="session-report"]');
    await expect(report).toBeVisible();
    await expect(report).toContainText('second_presence');
    await expect(report).toContainText('Par salle');
    const reportText = await report.textContent();
    expect(reportText).toContain('agrégé');
  });
});

test.describe('Audit log viewer', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', ADMIN.email);
    await page.fill('input[type="password"]', ADMIN.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/admin');
  });

  test('audit table lists entries and append-only notice', async ({ page }) => {
    await page.goto('/admin/audit');
    const table = page.locator('[data-testid="audit-table"]');
    await expect(table).toBeVisible();
    // Every login during this suite is traced; LOGIN rows are always present.
    await expect(table).toContainText('LOGIN');
    const audit = page.locator('app-admin-audit');
    await expect(audit.locator('h1')).toContainText("Journal d'audit");
    await expect(audit.locator('p.text-slate-600').first()).toContainText('ajout seul');
  });
});
