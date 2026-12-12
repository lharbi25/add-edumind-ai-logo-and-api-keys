import { test, expect, APIRequestContext } from '@playwright/test';

const TEACHER = { email: 'teacher@edumind.demo', password: 'demo-teacher-48' };
const STUDENT = { email: 'student@edumind.demo', password: 'demo-student-48' };
const API = 'http://localhost:8000/api/v1';

/** Pick a course with zero indexed documents through the API so the
 *  "no sources" scenario does not depend on dropdown position. */
async function pickEmptyCourse(request: APIRequestContext): Promise<string> {
  const res = await request.post(`${API}/auth/login`, { data: STUDENT });
  const token = (await res.json()).access_token;
  const courses = await (
    await request.get(`${API}/learning/courses`, {
      headers: { Authorization: `Bearer ${token}` },
    })
  ).json();
  const empty = (courses as { code: string; documents: number }[]).find(
    (c) => c.documents === 0
  );
  expect(empty, 'a course without documents must exist for this scenario').toBeTruthy();
  return empty.code;
}

test.describe('Academic knowledge base (M1)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', TEACHER.email);
    await page.fill('input[type="password"]', TEACHER.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/teacher');
  });

  test('teacher uploads a PDF that is chunked and indexed', async ({ page }) => {
    await page.goto('/teacher/knowledge');
    await expect(page.locator('app-teacher-knowledge h1')).toContainText('Base de connaissances');

    // pick DB201 course
    await page.selectOption('select', { index: 1 });

    // build a small PDF in-browser and upload it
    const pdf = await page.evaluate(() => {
      const lines = [
        'Cles et integrales relationnelles',
        '',
        'Une cle etrangere reference la cle primaire d une autre table.',
        'L integrite referentielle interdit les lignes orphelines.',
      ];
      // minimal valid PDF with one page of text
      const content = lines.map((l, i) => `BT /F1 12 Tf 72 ${770 - i * 20} Td (${l}) Tj ET`).join('\n');
      const objects = [
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
        `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
        '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
      ];
      let pdfStr = '%PDF-1.4\n';
      const offsets: number[] = [];
      objects.forEach((obj, i) => {
        offsets.push(pdfStr.length);
        pdfStr += `${i + 1} 0 obj\n${obj}\nendobj\n`;
      });
      const xrefPos = pdfStr.length;
      pdfStr += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
      offsets.forEach((off) => (pdfStr += `${String(off).padStart(10, '0')} 00000 n \n`));
      pdfStr += `trailer << /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF`;
      const bytes = new Uint8Array(pdfStr.length);
      for (let i = 0; i < pdfStr.length; i++) bytes[i] = pdfStr.charCodeAt(i) & 0xff;
      return bytes;
    });

    await page.setInputFiles('input[type="file"]', {
      name: 'e2e-course.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from(pdf),
    });
    await page.getByRole('button', { name: /Téléverser/ }).click();

    const list = page.locator('[data-testid="document-list"]');
    await expect(list).toContainText('e2e-course.pdf');
    await expect(list).toContainText('ready');
    // ingestion job completed and chunks produced
    await expect(list).toContainText('completed');
  });

  test('student searches and gets a grounded answer with citations', async ({ page }) => {
    // login as student
    await page.getByRole('button', { name: 'Déconnexion' }).click();
    await page.fill('input[type="email"]', STUDENT.email);
    await page.fill('input[type="password"]', STUDENT.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/student');

    await page.goto('/student/knowledge');
    await expect(page.locator('app-student-knowledge h1')).toContainText('Base de connaissances');
    await page.selectOption('select', { index: 1 });

    // hybrid search
    await page.locator('[data-testid="search-form"] input[type="text"]').fill('clé étrangère');
    await page.getByRole('button', { name: 'Rechercher' }).click();
    const results = page.locator('[data-testid="search-results"]');
    await expect(results).toBeVisible();
    await expect(results).toContainText(/vecteur|texte/);

    // grounded Q&A
    await page.getByRole('button', { name: /Demander/ }).click();
    const answer = page.locator('[data-testid="grounded-answer"]');
    await expect(answer).toBeVisible();
    await expect(answer).toContainText('Sources citées');
    await expect(answer.locator('.border-l-4').first()).toContainText(/\.pdf/);
  });

  test('refuses to answer without sources for a course with no documents', async ({ page, request }) => {
    await page.getByRole('button', { name: 'Déconnexion' }).click();
    await page.fill('input[type="email"]', STUDENT.email);
    await page.fill('input[type="password"]', STUDENT.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/student');

    // Resolve the empty course dynamically: document counts change as
    // tests upload new material (a hardcoded dropdown index rots).
    const emptyCourse = await pickEmptyCourse(request);
    await page.goto('/student/knowledge');
    const option = page.locator('select option', { hasText: emptyCourse });
    await expect(option).toHaveCount(1);
    await page.selectOption('select', await option.getAttribute('value'));
    await page.locator('[data-testid="search-form"] input[type="text"]').fill('cryptographie');
    await page.getByRole('button', { name: /Demander/ }).click();

    await expect(page.locator('[data-testid="refusal"]')).toBeVisible();
  });
});
