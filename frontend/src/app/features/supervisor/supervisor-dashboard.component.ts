/* Supervisor dashboard: institution overview, course analytics, comparisons,
students who may need support — every indicator explained, advisory only. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { LearningService } from '../../core/services/learning.service';
import { AnalyticsService } from '../../core/services/analytics.service';
import { Course } from '../../core/models/learning.model';
import {
  CourseAnalytics,
  CourseComparisonRow,
  InstitutionOverview,
  SupportStudent,
} from '../../core/models/analytics.model';

@Component({
  selector: 'app-supervisor-dashboard',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Pilotage pédagogique</p>
          <h1 class="page-title">Supervision pédagogique</h1>
          <p class="page-subtitle">
            Indicateurs agrégés au niveau établissement et cours. Chaque signal est consultatif,
            expliqué et appuyé par des données réelles — aucune décision disciplinaire ici.
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error">{{ error() }}</div>
      }

      <!-- Overview -->
      @if (overview(); as o) {
        <section class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4" data-testid="overview">
          <div class="stat-card">
            <div class="stat-icon bg-brand-50 text-brand-600">
              <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 0 0 2.625.372 9.337 9.337 0 0 0 4.121-.952 4.125 4.125 0 0 0-7.533-2.493M15 19.128v-.003c0-1.113-.285-2.16-.786-3.07M12 6.375a3.375 3.375 0 1 1-6.75 0 3.375 3.375 0 0 1 6.75 0Z" /></svg>
            </div>
            <h2 class="stat-value">{{ o.students }}</h2>
            <p class="stat-label">étudiants</p>
          </div>
          <div class="stat-card">
            <div class="stat-icon bg-mint-50 text-mint-600">
              <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" /></svg>
            </div>
            <h2 class="stat-value">{{ o.courses }}</h2>
            <p class="stat-label">cours actifs</p>
          </div>
          <div class="stat-card">
            <div class="stat-icon bg-amber-50 text-amber-600">
              <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5.586a1 1 0 0 1 .707.293l5.414 5.414a1 1 0 0 1 .293.707V19a2 2 0 0 1-2 2Z" /></svg>
            </div>
            <h2 class="stat-value">{{ o.mock_attempts }}</h2>
            <p class="stat-label">tentatives d'épreuves blanches</p>
          </div>
          <div class="stat-card">
            <div class="stat-icon bg-purple-50 text-purple-600">
              <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 0 1 3 19.875v-6.75Z" /></svg>
            </div>
            <h2 class="stat-value">{{ o.average_score !== null ? o.average_score + ' %' : '—' }}</h2>
            <p class="stat-label">score moyen</p>
          </div>
        </section>
      }

      <!-- Course selector + course analytics -->
      <section class="space-y-4" data-testid="course-analytics">
        <div class="card flex flex-wrap items-end gap-4 p-5">
          <div class="min-w-[16rem] flex-1">
            <label class="label">Cours analysé</label>
            <select [value]="selectedCourseId()" (change)="onCourseChange($any($event.target).value)" class="select">
              @for (course of courses(); track course.id) {
                <option [value]="course.id">{{ course.code }} — {{ course.title }}</option>
              }
            </select>
          </div>
        </div>

        @if (analytics(); as a) {
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="section-title">{{ a.course_code }} — {{ a.course_title }}</h3>
                <p class="section-subtitle">
                  {{ a.attempts }} tentative(s) · {{ a.students_with_attempt }} étudiant(s) actif(s)
                  · moyenne {{ a.average_score !== null ? a.average_score + ' %' : '—' }}
                  · 1<sup>re</sup> tentative
                  {{ a.first_try_average != null ? a.first_try_average + ' %' : '—' }}
                </p>
              </div>
            </div>
            <div class="card-body">
              @if (a.indicators.length) {
                <div class="mb-4 space-y-2">
                  <h4 class="text-sm font-bold uppercase tracking-wide text-ink-400">Signaux pédagogiques</h4>
                  @for (indicator of a.indicators; track indicator.indicator) {
                    <div class="border rounded p-3 text-sm" [ngClass]="indicatorClass(indicator.level)">
                      <div class="mb-1 flex items-center gap-2">
                        <span class="badge-slate">{{ indicator.level }}</span>
                        <span class="text-xs text-ink-500">{{ indicator.indicator }}</span>
                      </div>
                      <p class="text-ink-700">{{ indicator.explanation }}</p>
                    </div>
                  }
                </div>
              } @else {
                <p class="mb-4 text-sm text-ink-500">Aucun signal sur ce cours.</p>
              }

              <div class="bg-blue-50 rounded-xl border border-blue-200 p-3 text-sm text-blue-900">
                <strong>Accompagnement suggéré :</strong> {{ a.support_suggestion }}
              </div>
            </div>
          </div>
        }

        <!-- Students needing support -->
        @if (support(); as s) {
          <div class="card" data-testid="support-list">
            <div class="card-header">
              <h3 class="section-title">Étudiants à soutenir (consultatif)</h3>
            </div>
            <div class="card-body">
              @if (s.length) {
                <div class="space-y-2">
                  @for (student of s; track student.user_id) {
                    <div class="border rounded p-3 text-sm flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p class="text-ink-700">{{ student.reason }}</p>
                        <p class="text-xs text-ink-500">tendance : {{ student.trend }}</p>
                      </div>
                      <span class="badge-amber">{{ student.average_mastery }} %</span>
                    </div>
                  }
                </div>
              } @else {
                <p class="text-sm text-ink-500">
                  Aucun étudiant sous le seuil de maîtrise (ou cohorte trop petite pour l'analyse).
                </p>
              }
            </div>
          </div>
        }
      </section>

      <!-- Course comparison -->
      @if (comparison(); as rows) {
        <section class="table-wrap" data-testid="comparison">
          <div class="card-header">
            <h2 class="section-title">Comparaison des cours</h2>
          </div>
          <div class="table-scroll">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Cours</th>
                  <th>Moyenne</th>
                  <th>Tentatives</th>
                  <th>Étudiants actifs</th>
                  <th>Notions faibles</th>
                  <th>Signaux</th>
                </tr>
              </thead>
              <tbody>
                @for (row of rows; track row.course_id) {
                  <tr>
                    <td class="font-semibold text-ink-900">{{ row.course_code }}</td>
                    <td>{{ row.average_score !== null ? row.average_score + ' %' : '—' }}</td>
                    <td>{{ row.attempts }}</td>
                    <td>{{ row.students_with_attempt }}</td>
                    <td>{{ row.weak_concepts }}</td>
                    <td class="text-xs text-ink-500">{{ row.indicators.join(', ') || '—' }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    </div>
  `,
})
export class SupervisorDashboardComponent implements OnInit {
  private learningService = inject(LearningService);
  private analyticsService = inject(AnalyticsService);

  readonly overview = signal<InstitutionOverview | null>(null);
  readonly courses = signal<Course[]>([]);
  readonly selectedCourseId = signal('');
  readonly analytics = signal<CourseAnalytics | null>(null);
  readonly support = signal<SupportStudent[] | null>(null);
  readonly comparison = signal<CourseComparisonRow[] | null>(null);
  readonly error = signal('');

  ngOnInit(): void {
    this.analyticsService.overview().subscribe({
      next: (o) => this.overview.set(o),
      error: () => this.error.set('Impossible de charger la vue établissement.'),
    });
    this.analyticsService.courseComparison().subscribe({
      next: (body) => this.comparison.set(body.courses),
    });
    this.learningService.listCourses().subscribe((courses) => {
      this.courses.set(courses);
      if (courses.length) {
        this.selectedCourseId.set(courses[0].id);
        this.loadCourse();
      }
    });
  }

  onCourseChange(courseId: string): void {
    this.selectedCourseId.set(courseId);
    this.loadCourse();
  }

  loadCourse(): void {
    const courseId = this.selectedCourseId();
    if (!courseId) return;
    this.analyticsService.course(courseId).subscribe({
      next: (a) => this.analytics.set(a),
    });
    this.analyticsService.studentsNeedingSupport(courseId).subscribe({
      next: (body) => this.support.set(body.students),
    });
  }

  indicatorClass(level: string): string {
    if (level === 'high') return 'border-red-200 bg-red-50';
    if (level === 'medium') return 'border-amber-200 bg-amber-50';
    return 'border-slate-200 bg-slate-50';
  }
}
