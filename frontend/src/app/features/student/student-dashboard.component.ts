/* Student dashboard: course picker, summary, mock exam, results, progress. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { LearningService } from '../../core/services/learning.service';
import {
  AttemptSummary,
  Course,
  CourseSummary,
  LearningProgress,
  MockAttempt,
  MockExam,
} from '../../core/models/learning.model';

@Component({
  selector: 'app-student-dashboard',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Espace étudiant</p>
          <h1 class="page-title">Bonjour, {{ user()?.full_name?.split(' ')?.[0] || 'étudiant' }}</h1>
          <p class="page-subtitle">Révisez vos cours, générez une épreuve blanche et suivez votre progression.</p>
        </div>
        @if (progress(); as p) {
          <div class="hidden items-center gap-3 rounded-xl border border-ink-200 bg-white px-4 py-2.5 shadow-soft md:flex">
            <span class="text-xs font-semibold uppercase tracking-wide text-ink-400">Maîtrise globale</span>
            <span class="text-lg font-extrabold text-brand-700">{{ p.overall_mastery }} %</span>
          </div>
        }
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="student-error">{{ error() }}</div>
      }

      <!-- Course picker -->
      <section data-testid="course-list">
        <div class="mb-4 flex items-center justify-between">
          <div>
            <h2 class="section-title">Mes cours</h2>
            <p class="section-subtitle">Choisissez un cours pour réviser ou vous entraîner.</p>
          </div>
          <span class="badge-blue">{{ courses().length }} cours</span>
        </div>
        <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
          @for (course of courses(); track course.id) {
            <div class="card-pad bg-white card-hover group">
              <div class="mb-3 flex items-start justify-between gap-3">
                <div class="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-sm font-bold text-brand-600">{{ course.code.slice(0,2) }}</div>
                <span class="badge-slate">{{ course.documents }} doc(s)</span>
              </div>
              <h3 class="font-bold text-ink-900 transition group-hover:text-brand-700">{{ course.code }}</h3>
              <p class="mt-1 min-h-[2.5rem] text-sm text-ink-500">{{ course.title }}</p>
              <div class="mt-4 flex flex-wrap gap-2">
                <button (click)="summarize(course)" [disabled]="loading()" class="btn-secondary btn-sm">
                  <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5M3.75 17.25h10.5" /></svg>
                  Résumé
                </button>
                <button (click)="generateMock(course)" [disabled]="loading()" class="btn-success btn-sm">
                  <svg class="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6M9 8h6m6 4a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /></svg>
                  Épreuve blanche
                </button>
              </div>
            </div>
          } @empty {
            <div class="card-pad text-sm text-ink-500">Aucun cours disponible.</div>
          }
        </div>
      </section>

      <!-- Course summary -->
      @if (summary(); as s) {
        <section class="card" data-testid="course-summary">
          <div class="card-header">
            <div>
              <h2 class="section-title">Résumé — {{ s.course_title }}</h2>
              <p class="section-subtitle">Notions essentielles, questions/réponses et fiches de révision.</p>
            </div>
            <span class="badge" [ngClass]="s.generation?.provider === 'deterministic' ? 'badge-slate' : 'badge-blue'">
              {{ s.generation?.provider === 'deterministic' ? 'généré hors ligne' : 'généré par modèle' }}
            </span>
          </div>
          <div class="card-body grid grid-cols-1 gap-6 md:grid-cols-2">
            <div>
              <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Concepts clés</h3>
              <ul class="space-y-2">
                @for (concept of s.key_concepts; track concept) {
                  <li class="flex items-start gap-2 text-sm text-ink-700">
                    <span class="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500"></span>
                    <span>{{ concept }}</span>
                  </li>
                }
              </ul>
            </div>
            <div>
              <h3 class="mb-2 text-sm font-bold uppercase tracking-wide text-ink-400">Questions / réponses</h3>
              <div class="space-y-3">
                @for (qa of s.qa; track qa.question) {
                  <div class="rounded-xl border border-ink-100 bg-ink-50/50 p-3">
                    <p class="text-sm font-semibold text-ink-800">{{ qa.question }}</p>
                    <p class="mt-0.5 text-sm text-ink-500">{{ qa.answer }}</p>
                  </div>
                }
              </div>
              <h3 class="mb-2 mt-4 text-sm font-bold uppercase tracking-wide text-ink-400">Fiches</h3>
              <div class="flex flex-wrap gap-2">
                @for (card of s.flashcards; track card.front) {
                  <div class="rounded-lg border border-brand-100 bg-brand-50 px-3 py-2 text-sm">
                    <span class="font-semibold text-brand-700">{{ card.front }}</span>
                    <span class="text-ink-500"> — {{ card.back }}</span>
                  </div>
                }
              </div>
            </div>
          </div>
          <div class="border-t border-ink-100 px-5 py-3 text-xs text-ink-400 sm:px-6">
            Sources : {{ s.sources.join(', ') || 'aucune' }}
          </div>
        </section>
      }

      <!-- Mock exam -->
      @if (mockExam(); as m) {
        <section class="card" data-testid="mock-exam">
          <div class="card-header">
            <div>
              <h2 class="section-title">{{ m.title }}</h2>
              <p class="section-subtitle">{{ m.blueprint.total }} questions — {{ m.blueprint.mcq }} QCM / {{ m.blueprint.open }} ouvertes</p>
            </div>
            <span class="badge-amber">Entraînement</span>
          </div>
          <form (ngSubmit)="submitAnswers()" class="card-body space-y-4">
            @for (q of m.questions; track q.id; let qi = $index) {
              <div class="rounded-xl border border-ink-200 p-4">
                <div class="mb-2 flex items-start gap-2">
                  <span class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-bold text-brand-700">{{ qi + 1 }}</span>
                  <p class="text-sm font-semibold text-ink-800">
                    {{ q.text }}
                    @if (q.type === 'open') { <span class="ml-1 text-xs font-normal text-ink-400">(réponse ouverte)</span> }
                  </p>
                </div>
                @if (q.type === 'mcq' && q.options) {
                  <div class="ml-8 space-y-1.5">
                    @for (option of q.options; track option; let i = $index) {
                      <label class="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-sm text-ink-700 transition hover:bg-ink-50">
                        <input type="radio" class="checkbox !rounded-full" [name]="q.id" [value]="i" [checked]="answers()[q.id] === i" (change)="setAnswer(q.id, i)" />
                        {{ option }}
                      </label>
                    }
                  </div>
                } @else {
                  <textarea class="input ml-8 w-[calc(100%-2rem)] resize-none" rows="2" placeholder="Votre réponse…" [value]="answers()[q.id] ?? ''" (input)="setAnswer(q.id, $any($event.target).value)"></textarea>
                }
              </div>
            }
            <div class="flex items-center justify-between border-t border-ink-100 pt-4">
              <span class="text-sm text-ink-500">{{ answeredCount() }} / {{ m.questions.length }} répondue(s)</span>
              <button type="submit" [disabled]="loading() || answeredCount() === 0" class="btn-success">
                {{ loading() ? 'Correction…' : 'Soumettre mes réponses' }}
              </button>
            </div>
          </form>
        </section>
      }

      <!-- Grading results -->
      @if (attempt(); as a) {
        <section class="card" data-testid="mock-result">
          <div class="card-header">
            <div>
              <h2 class="section-title">Résultats</h2>
              <p class="section-subtitle">Correction déterministe, justifiée question par question.</p>
            </div>
            <span class="badge-blue text-base">{{ a.score }} / {{ a.max_score }}</span>
          </div>
          <div class="card-body space-y-2">
            @for (f of a.feedback; track f.question_id) {
              <div class="border rounded-xl p-3 text-sm" [ngClass]="f.correct ? 'border-mint-400/40 bg-mint-50' : 'border-rose-200 bg-rose-50'">
                <div class="mb-1 flex items-center justify-between gap-2">
                  <span class="font-semibold text-ink-800">{{ f.question_id }}. {{ f.text }}</span>
                  <span class="badge-slate">{{ f.earned }}/{{ f.max }} pts</span>
                </div>
                <p class="text-ink-600">{{ f.justification }}</p>
              </div>
            }
          </div>
          @if (a.weaknesses.length) {
            <div class="mx-5 mb-5 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:mx-6">
              <h3 class="mb-1 font-semibold text-amber-900">Points à réviser</h3>
              <ul class="list-inside list-disc space-y-0.5 text-sm text-amber-900">
                @for (w of a.weaknesses; track w) {
                  <li>{{ w }}</li>
                }
              </ul>
            </div>
          }
          @if (a.recommendation) {
            <div class="mx-5 mb-5 rounded-xl border border-brand-100 bg-brand-50 p-4 text-sm text-brand-800 sm:mx-6">
              <strong>Recommandation :</strong> {{ a.recommendation }}
            </div>
          }
        </section>
      }

      <!-- Progress -->
      @if (progress(); as p) {
        <section class="card" data-testid="progress">
          <div class="card-header">
            <div>
              <h2 class="section-title">Ma progression</h2>
              <p class="section-subtitle">Maîtrise estimée par concept, mise à jour après chaque épreuve.</p>
            </div>
            <span class="badge-blue">maîtrise globale {{ p.overall_mastery }} %</span>
          </div>
          <div class="card-body">
            @if (p.concepts.length) {
              <div class="space-y-3">
                @for (c of p.concepts; track c.concept) {
                  <div class="flex items-center gap-3 text-sm">
                    <span class="w-40 shrink-0 truncate text-ink-700">{{ c.concept }}</span>
                    <div class="progress-track flex-1">
                      <div class="progress-bar" [ngClass]="c.score >= 60 ? '!bg-mint-500' : '!bg-amber-500'" [style.width.%]="c.score"></div>
                    </div>
                    <span class="w-12 text-right font-semibold text-ink-600">{{ c.score }} %</span>
                  </div>
                }
              </div>
            } @else {
              <div class="empty-state">
                <div class="empty-icon">
                  <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 0 1 3 19.875v-6.75ZM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 0 1-1.125-1.125V8.625ZM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 0 1-1.125-1.125V4.125Z" /></svg>
                </div>
                <p class="text-sm font-semibold text-ink-700">Votre profil est encore vide</p>
                <p class="text-sm text-ink-500">Passez une première épreuve blanche pour construire votre progression.</p>
              </div>
            }
            @if (p.weaknesses.length) {
              <p class="mt-4 text-sm text-ink-700"><strong>Faiblesses :</strong> {{ p.weaknesses.join(', ') }}</p>
            }
            <div class="mt-4 rounded-xl border border-brand-100 bg-brand-50 p-3 text-sm text-brand-800">
              {{ p.recommendation }}
            </div>
          </div>
        </section>
      }

      <!-- Attempt history -->
      <section class="card" data-testid="attempt-history">
        <div class="card-header">
          <div>
            <h2 class="section-title">Historique d'entraînement</h2>
            <p class="section-subtitle">Vos épreuves blanches passées, de la plus récente à la plus ancienne.</p>
          </div>
          <span class="badge-blue">{{ attemptsTotal() }} tentative(s)</span>
        </div>
        <div class="card-body">
          @if (attempts().length) {
            <div class="table-scroll">
              <table class="data-table">
                <thead>
                  <tr><th>Date</th><th>Score</th><th>Points à réviser</th></tr>
                </thead>
                <tbody>
                  @for (a of attempts(); track a.id) {
                    <tr>
                      <td class="text-ink-500">{{ a.created_at | date: 'short' }}</td>
                      <td>
                        <span class="badge" [ngClass]="scoreClass(a)">
                          {{ a.score ?? 0 }} / {{ a.max_score ?? 0 }}
                        </span>
                      </td>
                      <td class="text-ink-500">{{ a.weaknesses.join(', ') || '—' }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="empty-state">
              <p class="text-sm font-semibold text-ink-700">Aucune tentative enregistrée</p>
              <p class="text-sm text-ink-500">Générez une épreuve blanche puis soumettez vos réponses pour la voir apparaître ici.</p>
            </div>
          }
        </div>
      </section>
    </div>
  `,
})
export class StudentDashboardComponent implements OnInit {
  private authService = inject(AuthService);
  private learningService = inject(LearningService);

  user = this.authService.user;
  readonly courses = signal<Course[]>([]);
  readonly summary = signal<CourseSummary | null>(null);
  readonly mockExam = signal<MockExam | null>(null);
  readonly answers = signal<Record<string, unknown>>({});
  readonly attempt = signal<MockAttempt | null>(null);
  readonly attempts = signal<AttemptSummary[]>([]);
  readonly attemptsTotal = signal(0);
  readonly progress = signal<LearningProgress | null>(null);
  readonly loading = signal(false);
  readonly error = signal('');

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.learningService.listCourses().subscribe({
      next: (courses) => this.courses.set(courses),
      error: () => this.error.set('Impossible de charger les cours.'),
    });
    this.learningService.progress().subscribe({
      next: (p) => this.progress.set(p),
    });
    this.loadAttempts();
  }

  loadAttempts(): void {
    this.learningService.listMyAttempts().subscribe({
      next: (result) => {
        this.attempts.set(result.items);
        this.attemptsTotal.set(result.total);
      },
    });
  }

  scoreClass(a: AttemptSummary): string {
    const max = a.max_score ?? 1;
    return (a.score ?? 0) / Math.max(max, 1) >= 0.5 ? 'badge-green' : 'badge-amber';
  }

  answeredCount(): number {
    return Object.keys(this.answers()).length;
  }

  summarize(course: Course): void {
    this.loading.set(true);
    this.error.set('');
    this.learningService.summarize(course.code).subscribe({
      next: (s) => {
        this.summary.set(s);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Le résumé a échoué.');
        this.loading.set(false);
      },
    });
  }

  generateMock(course: Course): void {
    this.loading.set(true);
    this.error.set('');
    this.attempt.set(null);
    this.answers.set({});
    this.learningService.generateMockExam(course.code, 10).subscribe({
      next: (m) => {
        this.mockExam.set(m);
        this.loading.set(false);
      },
      error: () => {
        this.error.set("La génération de l'épreuve a échoué.");
        this.loading.set(false);
      },
    });
  }

  setAnswer(questionId: string, value: unknown): void {
    this.answers.update((a) => ({ ...a, [questionId]: value }));
  }

  submitAnswers(): void {
    const mock = this.mockExam();
    if (!mock) return;
    this.loading.set(true);
    this.learningService.grade(mock.id, this.answers()).subscribe({
      next: (a) => {
        this.attempt.set(a);
        this.mockExam.set(null);
        this.loading.set(false);
        this.learningService.progress().subscribe((p) => this.progress.set(p));
        this.loadAttempts();
      },
      error: () => {
        this.error.set('La correction a échoué.');
        this.loading.set(false);
      },
    });
  }
}
