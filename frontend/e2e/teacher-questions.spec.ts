import { test, expect, APIRequestContext } from '@playwright/test';

const TEACHER = { email: 'teacher@edumind.demo', password: 'demo-teacher-48' };
const STUDENT = { email: 'student@edumind.demo', password: 'demo-student-48' };
const API = 'http://localhost:8000/api/v1';
const DB201 = '4edd1f69-d743-4547-9963-7104dd8d101b';

async function loginToken(
  request: APIRequestContext,
  creds: { email: string; password: string }
): Promise<string> {
  const res = await request.post(`${API}/auth/login`, { data: creds });
  expect(res.ok()).toBeTruthy();
  return (await res.json()).access_token;
}

/** Minimal valid one-page PDF whose lines embed unique markers so the
 * generated questions can never be near-duplicates of previous runs. */
function buildUniquePdf(tag: string): Buffer {
  const themes = [
    'Le verrouillage optimiste utilise des numeros de version',
    'Les index B-tree accelerent les recherches par intervalle',
    'La normalisation troisieme forme elimine les dependances transitives',
    'Les transactions ACID garantissent la coherence des donnees',
    'Le controle d acces role base limite les privileges utilisateur',
  ];
  const lines = themes.map((t, i) => `${t} ${tag}${i}${tag.slice(0, 16)} en base.`);
  const content = lines
    .map((l, i) => `BT /F1 12 Tf 72 ${770 - i * 20} Td (${l}) Tj ET`)
    .join('\n');
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
  ];
  let pdf = '%PDF-1.4\n';
  const offsets: number[] = [];
  objects.forEach((obj, i) => {
    offsets.push(pdf.length);
    pdf += `${i + 1} 0 obj\n${obj}\nendobj\n`;
  });
  const xref = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  offsets.forEach((off) => {
    pdf += `${String(off).padStart(10, '0')} 00000 n \n`;
  });
  pdf += `trailer << /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  // The content is plain ASCII, so UTF-8 encoding is byte-identical.
  return new TextEncoder().encode(pdf);
}

/** Upload a unique course document so generation works from fresh evidence. */
async function uploadUniqueDoc(
  request: APIRequestContext,
  token: string
): Promise<void> {
  const tag = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
  const pdf = buildUniquePdf(tag);
  // Hand-rolled multipart body: Playwright's FormData serialization does not
  // produce a part FastAPI accepts for the UploadFile field.
  const boundary = `----eduminde2e${Date.now()}`;
  const pre = `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="e2e-questions-${tag}.pdf"\r\nContent-Type: application/pdf\r\n\r\n`;
  const post = `\r\n--${boundary}--\r\n`;
  const body = new Uint8Array(pre.length + pdf.length + post.length);
  body.set(new TextEncoder().encode(pre), 0);
  body.set(pdf, pre.length);
  body.set(new TextEncoder().encode(post), pre.length + pdf.length);
  const res = await request.post(`${API}/knowledge/courses/${DB201}/documents`, {
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': `multipart/form-data; boundary=${boundary}`,
    },
    data: Buffer.from(body),
  });
  expect(res.status()).toBe(201);
}

/** First bank row that is a draft without error-severity validation chips. */
function approvableRow(page: import('@playwright/test').Page) {
  return page
    .locator('table.data-table tbody tr')
    .filter({ has: page.locator('.badge-slate') })
    .filter({ hasNot: page.locator('.badge-red') })
    .first();
}

test.describe('Teacher question generation and exam builder', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', TEACHER.email);
    await page.fill('input[type="password"]', TEACHER.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/teacher');
  });

  test('generation produces honest offline drafts, then teacher reviews them', async ({ page, request }) => {
    const token = await loginToken(request, TEACHER);
    await uploadUniqueDoc(request, token);

    await page.goto('/teacher/questions');
    await expect(page.getByText('Banque de questions')).toBeVisible();

    // Pick DB201 (it carries knowledge evidence; the first course, ALG301,
    // has no documents and generation must honestly refuse it).
    const db201 = page.locator('select#gen-course option', { hasText: 'DB201' });
    await expect(db201).toHaveCount(1);
    await page.selectOption('select#gen-course', await db201.getAttribute('value'));

    // Generate drafts from the course corpus (LLM_MODE=offline ->
    // deterministic fallback, honestly attributed).
    await page.click('button:has-text("Générer (brouillons)")');
    await expect(page.getByText('en brouillon — relecture requise')).toBeVisible({ timeout: 30000 });
    await expect(page.getByText('Fallback déterministe (hors ligne)')).toBeVisible();

    // Draft questions appear in the bank.
    await expect(page.locator('table.data-table tbody tr .badge-slate').first()).toBeVisible();

    // Reject the first draft: the comment dialog is mandatory.
    page.once('dialog', (dialog) => dialog.accept('E2E : question trop proche du cours.'));
    await page.locator('table.data-table tbody tr').first().locator('button:has-text("Rejeter")').click();
    await expect(page.locator('table.data-table tbody tr .badge-red').first()).toBeVisible({ timeout: 15000 });

    // Approve an approvable draft (no error-severity validation chip).
    const row = approvableRow(page);
    await expect(row).toBeVisible({ timeout: 15000 });
    await row.locator('button:has-text("Approuver")').click();
    await expect(page.locator('table.data-table tbody tr .badge-green').first()).toBeVisible({ timeout: 15000 });
    await expect(page.locator('table.data-table')).toContainText('approved');

    // The validation gate must also block invalid drafts server-side: find
    // a blocked draft through the API and confirm approval is refused.
    const bank = await (
      await request.get(`${API}/questions?course_id=${DB201}&limit=100`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    ).json();
    const blocked = bank.items.find(
      (q: { status: string; validation_report: { severity: string }[] }) =>
        q.status === 'draft' &&
        (q.validation_report || []).some((i) => i.severity === 'error')
    );
    if (blocked) {
      const attempt = await request.post(
        `${API}/questions/${blocked.id}/review`,
        { headers: { Authorization: `Bearer ${token}` }, data: { decision: 'approved' } }
      );
      expect(attempt.status()).toBe(409);
      expect((await attempt.text())).toContain('QUESTION_BLOCKED_BY_VALIDATION');
    }
  });

  test('similar-question generation keeps the concept with different wording', async ({ page }) => {
    await page.goto('/teacher/questions');
    await expect(page.getByText('Banque de questions')).toBeVisible();
    const db201 = page.locator('select#gen-course option', { hasText: 'DB201' });
    await expect(db201).toHaveCount(1);
    await page.selectOption('select#gen-course', await db201.getAttribute('value'));

    const variantBadges = page.locator('table.data-table').getByText('Variante');
    const before = await variantBadges.count();

    await page.locator('table.data-table tbody tr').first().locator('button:has-text("Variante")').click();
    await expect(page.getByText('variante(s) générée(s)')).toBeVisible({ timeout: 30000 });

    // The new rows carry the "Variante" source badge (similarity engine origin).
    await expect.poll(async () => variantBadges.count(), { timeout: 15000 }).toBeGreaterThan(before);
  });

  test('exam builder: attach, similar exam, publish, and students are blocked from answers', async ({ page, request }) => {
    const token = await loginToken(request, TEACHER);
    await uploadUniqueDoc(request, token);

    await page.goto('/teacher/questions');
    const db201 = page.locator('select#gen-course option', { hasText: 'DB201' });
    await expect(db201).toHaveCount(1);
    await page.selectOption('select#gen-course', await db201.getAttribute('value'));

    // Self-arranged preconditions: fresh drafts + one approved question.
    await page.click('button:has-text("Générer (brouillons)")');
    await expect(page.getByText('en brouillon — relecture requise')).toBeVisible({ timeout: 30000 });
    const row = approvableRow(page);
    await expect(row).toBeVisible({ timeout: 15000 });
    await row.locator('button:has-text("Approuver")').click();
    await expect(page.locator('table.data-table tbody tr .badge-green').first()).toBeVisible({ timeout: 15000 });

    // Create a fresh draft exam for this course through the API.
    const created = await request.post(`${API}/exams`, {
      headers: { Authorization: `Bearer ${token}` },
      data: {
        course_id: DB201,
        title: `E2E Examen Banque ${Date.now()}`,
        starts_at: new Date(Date.now() + 90 * 24 * 3600 * 1000).toISOString(),
        duration_min: 45,
      },
    });
    expect(created.ok()).toBeTruthy();
    const exam = await created.json();

    // Select it in the builder (the exams list is course-scoped).
    await page.click('button:has-text("Rafraîchir")');
    await page.selectOption('select#exam-select', exam.id);

    // Attach the first approved question.
    await page
      .locator('p:has-text("Attacher une question approuvée")')
      .locator('xpath=following-sibling::div[1]/button')
      .first()
      .click();
    await expect(page.getByText('Question attachée.')).toBeVisible({ timeout: 15000 });

    // Similar-exam generation produces a reviewed draft variant set.
    await page.click('button:has-text("Générer un examen similaire")');
    await expect(page.locator('section:has-text("Examen similaire généré")')).toBeVisible({ timeout: 60000 });

    // Publish is the explicit teacher approval act.
    await page.click('button:has-text("Publier")');
    await expect
      .poll(async () => {
        const res = await request.get(`${API}/exams/${exam.id}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        return (await res.json()).status;
      }, { timeout: 20000 })
      .toBe('published');

    // Students never reach exam internals nor the answer key.
    const studentToken = await loginToken(request, STUDENT);
    const studentExam = await request.get(`${API}/exams/${exam.id}`, {
      headers: { Authorization: `Bearer ${studentToken}` },
    });
    expect(studentExam.status()).toBe(403);
    const answerKey = await request.get(`${API}/exams/${exam.id}/answer-key`, {
      headers: { Authorization: `Bearer ${studentToken}` },
    });
    expect(answerKey.status()).toBe(403);
  });
});
