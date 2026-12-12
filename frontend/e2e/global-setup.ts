/* Playwright global setup: arrange test fixtures before the suite.
 *
 * The review-console specs consume pending proctoring incidents; the seeded
 * ones run out on a long-lived database. The backend fixture script creates
 * fresh pending incidents through the same ORM path the backend tests use.
 */
import { execSync } from 'child_process';
import path from 'path';

export default async function globalSetup(): Promise<void> {
  const backend = path.join(__dirname, '..', '..', 'backend');
  execSync('uv run python scripts/e2e_fixtures.py', {
    cwd: backend,
    stdio: 'inherit',
  });
}
