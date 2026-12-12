/* Teacher dashboard: real courses, exams, sessions and learning oversight. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { ExamsService } from '../../core/services/exams.service';
import { LearningService } from '../../core/services/learning.service';
import { ProctoringService } from '../../core/services/proctoring.service';
import { Exam } from '../../core/models/exam.model';
import { Course } from '../../core/models/learning.model';
import { ProctoringSession } from '../../core/models/proctoring.model';

@Component({
  selector: 'app-teacher-dashboard',
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Espace enseignant</p>
          <h1 class="page-title">Tableau de bord</h1>
          <p class="page-subtitle">Bienvenue {{ user()?.full_name }} — vos cours, vos examens et la surveillance des épreuves.</p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error">{{ error() }}</div>
      }

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div class="stat-card">
          <div class="stat-icon">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" /></svg>
          </div>
          <div>
            <div class="stat-value">{{ courses().length }}</div>
            <div class="stat-label">Cours actifs de l'établissement</div>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon !bg-amber-50 !text-amber-600">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 5.25h6M7.5 3.75h9A2.25 2.25 0 0 1 18.75 6v13.5A2.25 2.25 0 0 1 16.5 21.75h-9A2.25 2.25 0 0 1 5.25 19.5V6A2.25 2.25 0 0 1 7.5 3.75Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6M9 16.5h6" /></svg>
          </div>
          <div>
            <div class="stat-value">{{ exams().length }}</div>
            <div class="stat-label">Examens planifiés, brouillons ou publiés</div>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon !bg-rose-50 !text-rose-600">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z" /></svg>
          </div>
          <div>
            <div class="stat-value">{{ pendingIncidents() }}</div>
            <div class="stat-label">Incidents en attente d'examen humain</div>
          </div>
        </div>
      </div>

      <section>
        <div class="mb-3 flex items-center justify-between">
          <h2 class="section-title">Cours enseignés</h2>
          <a routerLink="/teacher/knowledge" class="link-action">Gérer les supports</a>
        </div>
        <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
          @for (course of courses(); track course.id) {
            <div class="card-pad card-hover">
              <div class="mb-3 flex items-start justify-between gap-3">
                <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-sm font-bold text-brand-600">{{ course.code.slice(0, 2) }}</div>
                <span class="badge-slate">{{ course.documents }} doc(s)</span>
              </div>
              <h3 class="font-bold text-ink-900">{{ course.code }}</h3>
              <p class="mt-1 text-sm text-ink-500">{{ course.title }}</p>
            </div>
          } @empty {
            <div class="card-pad text-sm text-ink-500">Aucun cours.</div>
          }
        </div>
      </section>

      <section class="table-wrap">
        <div class="card-header">
          <h2 class="section-title">Examens à venir</h2>
          <a routerLink="/orchestrator" class="link-action">Planifier un examen</a>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Titre</th>
                <th>Date</th>
                <th>Durée</th>
                <th>Statut</th>
              </tr>
            </thead>
            <tbody>
              @for (exam of exams(); track exam.id) {
                <tr>
                  <td class="font-semibold text-ink-900">{{ exam.title }}</td>
                  <td>{{ exam.starts_at | date:'short' }}</td>
                  <td>{{ exam.duration_min }} min</td>
                  <td><span class="badge-blue capitalize">{{ exam.status }}</span></td>
                </tr>
              } @empty {
                <tr><td colspan="4" class="py-8 text-center text-ink-400">Aucun examen.</td></tr>
              }
            </tbody>
          </table>
        </div>
      </section>

      <section class="card-pad">
        <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 class="section-title">Sessions de surveillance</h2>
          <a routerLink="/proctoring" class="link-action">Ouvrir la console →</a>
        </div>
        <div class="grid grid-cols-1 gap-3 md:grid-cols-2">
          @for (session of sessions(); track session.id) {
            <div class="rounded-xl border border-ink-200 p-3">
              <div class="flex items-center justify-between gap-2">
                <p class="font-semibold text-ink-800">{{ session.room_code }} — {{ session.source }}</p>
                <span class="badge-amber">{{ session.pending_incidents }} en attente</span>
              </div>
              <p class="mt-1 text-xs text-ink-500">Rétention jusqu'au {{ session.retention_until | date:'shortDate' }}</p>
            </div>
          } @empty {
            <p class="text-sm text-ink-500">Aucune session ouverte.</p>
          }
        </div>
      </section>

      <section class="card-pad">
        <h2 class="section-title mb-2">Suivi des apprentissages</h2>
        <p class="mb-3 text-sm text-ink-500">
          Consultez la progression d'un étudiant (maîtrise par concept, faiblesses, recommandations)
          via l'API <code class="kbd">/learning/progress?user_id=…</code> — la console étudiante reste
          accessible en vous connectant avec le compte de démonstration.
        </p>
        <a routerLink="/orchestrator" class="link-action">Planifier une épreuve avec l'orchestrateur →</a>
      </section>
    </div>
  `,
})
export class TeacherDashboardComponent implements OnInit {
  private authService = inject(AuthService);
  private examsService = inject(ExamsService);
  private learningService = inject(LearningService);
  private proctoringService = inject(ProctoringService);

  user = this.authService.user;
  readonly courses = signal<Course[]>([]);
  readonly exams = signal<Exam[]>([]);
  readonly sessions = signal<ProctoringSession[]>([]);
  readonly pendingIncidents = signal(0);
  readonly error = signal('');

  ngOnInit(): void {
    this.learningService.listCourses().subscribe({
      next: (courses) => this.courses.set(courses),
      error: () => this.error.set('Impossible de charger les cours.'),
    });
    this.examsService.listExams().subscribe({
      next: (exams) => this.exams.set(exams),
    });
    this.proctoringService.listSessions().subscribe({
      next: (sessions) => this.sessions.set(sessions),
    });
    this.proctoringService.listIncidents({ status: 'pending' }).subscribe({
      next: (body) => this.pendingIncidents.set(body.total),
    });
  }
}
