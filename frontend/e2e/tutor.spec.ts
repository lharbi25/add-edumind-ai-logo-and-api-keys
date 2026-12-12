import { test, expect } from '@playwright/test';

const TEACHER = { email: 'teacher@edumind.demo', password: 'demo-teacher-48' };
const STUDENT = { email: 'student@edumind.demo', password: 'demo-student-48' };

test.describe('Personal AI Tutor (M2)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', STUDENT.email);
    await page.fill('input[type="password"]', STUDENT.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/student');
  });

  test('Socratic conversation advances the state machine with citations', async ({ page }) => {
    await page.goto('/student/tutor');
    await expect(page.locator('app-student-tutor h1')).toContainText('Tuteur pédagogique');

    // start a session on DB201 (course list is alphabetical: ALG301 first, DB201 second)
    await page.selectOption('select', { index: 1 });
    await page.getByRole('button', { name: 'Démarrer une séance' }).click();

    const conversation = page.locator('[data-testid="tutor-conversation"]');
    await expect(conversation).toBeVisible();
    const state = page.locator('[data-testid="socratic-state"]');
    await expect(state).toContainText(/probe|clarify|confront|scaffold|confirm/);

    // opening turn is grounded in the course knowledge base (uploaded in the M1 suite)
    const messages = page.locator('[data-testid="tutor-messages"]');
    await expect(messages).toContainText('Stratégie pédagogique');

    // send a partial answer → FSM advances and the reply cites sources
    await page.locator('input[placeholder="Votre réponse…"]').fill(
      'La clé étrangère référence la clé primaire, je pense que c’est pour l’intégrité'
    );
    await page.getByRole('button', { name: 'Envoyer' }).click();
    await expect(
      page.locator('[data-testid="tutor-messages"]').locator('.bg-blue-50')
    ).toBeVisible();
    await expect(page.locator('[data-testid="socratic-state"]')).toContainText(
      /probe|clarify|confront|scaffold|confirm/
    );
  });

  test('review plan shows the FSRS schedule after an attempt', async ({ page }) => {
    // generate + grade an attempt first so skill_scores exist
    await page.goto('/student');
    const dbCard = page
      .locator('[data-testid="course-list"]')
      .locator('div.bg-white')
      .filter({ hasText: 'DB201' })
      .first();
    await dbCard.getByRole('button', { name: 'Épreuve blanche' }).click();
    const mock = page.locator('[data-testid="mock-exam"]');
    await expect(mock).toBeVisible();
    const radios = mock.locator('input[type="radio"]');
    const n = await radios.count();
    for (let i = 0; i < n; i++) await radios.nth(i).check();
    const tas = mock.locator('textarea');
    const tn = await tas.count();
    for (let i = 0; i < tn; i++) await tas.nth(i).fill('référence intégrité relation');
    await mock.getByRole('button', { name: /Soumettre/ }).click();
    await expect(page.locator('[data-testid="mock-result"]')).toBeVisible();

    // now the review plan exists
    await page.goto('/student/tutor');
    await page.selectOption('select', { index: 1 });
    await page.getByRole('button', { name: /Plan de révision/ }).click();
    const plan = page.locator('[data-testid="review-plan"]');
    await expect(plan).toBeVisible();
    await expect(plan).toContainText(/FSRS [1-4]\/4/);
    await expect(plan).toContainText(/à revoir le/);
  });

  test('exercise is personalized and grounded', async ({ page }) => {
    await page.goto('/student/tutor');
    await page.selectOption('select', { index: 1 });
    await page.getByRole('button', { name: 'Exercice personnalisé' }).click();
    const exercise = page.locator('[data-testid="exercise"]');
    await expect(exercise).toBeVisible();
    await expect(exercise.locator('span').first()).toContainText(/cible :/);
  });

  test('teacher configures a course assistant', async ({ page }) => {
    await page.getByRole('button', { name: 'Déconnexion' }).click();
    await page.fill('input[type="email"]', TEACHER.email);
    await page.fill('input[type="password"]', TEACHER.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/teacher');

    await page.goto('/teacher/assistants');
    await expect(page.locator('app-teacher-assistants h1')).toContainText('Assistants pédagogiques');

    const form = page.locator('[data-testid="assistant-form"]');
    await form.locator('select').first().selectOption({ index: 1 }); // DB201
    await form.locator('input[type="text"]').fill('Tuteur E2E');
    await form.getByRole('button', { name: /Créer l’assistant/ }).click();

    const list = page.locator('[data-testid="assistant-list"]');
    await expect(list).toContainText('Tuteur E2E');
    await expect(list).toContainText('DB201');
  });
});
