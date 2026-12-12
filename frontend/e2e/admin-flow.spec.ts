import { test, expect } from '@playwright/test';

const ADMIN = {
  email: 'admin@edumind.demo',
  password: 'demo-admin-48',
};

test.describe('Admin flow', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', ADMIN.email);
    await page.fill('input[type="password"]', ADMIN.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/admin');
  });

  test('rooms page renders live room data', async ({ page }) => {
    await page.goto('/admin/rooms');
    await expect(page.locator('app-admin-rooms h1')).toContainText('Salles et disponibilité');
    await expect(page.locator('app-admin-rooms table tbody tr')).toHaveCount(12);
    await expect(page.locator('app-admin-rooms table')).toContainText('AMPHI-A');
  });

  test('exams page renders live exam data', async ({ page }) => {
    await page.goto('/admin/exams');
    await expect(page.locator('app-admin-exams h1')).toContainText('Examens et affectations');
    await expect(page.locator('app-admin-exams table tbody tr').first()).toBeVisible();
    await expect(page.locator('app-admin-exams table')).toContainText('Examen Programmation Web');
  });

  test('rooms filter by building works', async ({ page }) => {
    await page.goto('/admin/rooms');
    await page.fill('input[formcontrolname="building"]', 'Lettres');
    await page.click('button[type="submit"]');
    await expect(page.locator('table tbody tr')).toHaveCount(5);
  });

  test('admin can create an exam', async ({ page }) => {
    await page.goto('/admin/exams');
    const title = `E2E Examen Admin ${Date.now()}`;
    await page.fill('input[formcontrolname="title"]', title);
    await page.fill('input[formcontrolname="starts_at"]', '2027-06-15T10:00');
    await page.fill('input[formcontrolname="duration_min"]', '90');
    await page.click('button:has-text("Créer un examen")');
    await expect(page.locator('table')).toContainText(title, { timeout: 15000 });
  });

  test('admin users page lists, filters and archives accounts', async ({ page }) => {
    await page.goto('/admin/users');
    await expect(page.locator('app-admin-users h1')).toContainText('Gestion des utilisateurs');
    await expect(page.locator('[data-testid="users-count"]')).toBeVisible();

    // The seeded accounts are listed.
    await expect(page.locator('table')).toContainText('admin@edumind.demo');
    await expect(page.locator('table')).toContainText('teacher@edumind.demo');

    // Role filter narrows the list.
    await page.selectOption('[data-testid="user-role-filter"]', 'teacher');
    await expect(page.locator('[data-testid="users-count"]')).toContainText(/compte/);
    const rows = page.locator('table tbody tr');
    expect(await rows.count()).toBeGreaterThan(0);
    for (const row of await rows.all()) {
      await expect(row).toContainText('teacher');
    }
    await page.selectOption('[data-testid="user-role-filter"]', '');

    // Create a disposable account, archive it, then see it disappear.
    const email = `e2e.${Date.now()}@edumind-demo.net`;
    await page.fill('[data-testid="user-create-name"]', 'Compte E2E');
    await page.fill('[data-testid="user-create-email"]', email);
    await page.fill('[data-testid="user-create-password"]', 'e2e-password-48');
    await page.click('[data-testid="user-create-submit"]');
    await expect(page.locator('[data-testid="users-notice"]')).toContainText(email, { timeout: 15000 });

    // Archive it through the API (row buttons are dynamic); the account
    // vanishes from the default list.
    const login = await page.request.post('http://localhost:8000/api/v1/auth/login', {
      data: ADMIN,
    });
    const token = (await login.json()).access_token;
    const users = await (await page.request.get('http://localhost:8000/api/v1/users', {
      headers: { Authorization: `Bearer ${token}` },
    })).json();
    const target = users.find((u: { email: string }) => u.email === email);
    expect(target).toBeTruthy();
    await page.request.post(`http://localhost:8000/api/v1/users/${target.id}/archive`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    await page.reload();
    await expect(page.locator('table')).not.toContainText(email);
  });
});
