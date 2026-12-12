/* Admin exam management page with allocation and CSV export. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ExamsService } from '../../core/services/exams.service';
import { Exam, SeatingPlan } from '../../core/models/exam.model';

@Component({
  selector: 'app-admin-exams',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Planification</p>
          <h1 class="page-title">Examens et affectations</h1>
          <p class="page-subtitle">Créez un examen, affectez automatiquement les salles puis exportez la liste de présence.</p>
        </div>
      </div>

      <form [formGroup]="createForm" (ngSubmit)="createExam()" class="card grid grid-cols-1 gap-4 p-5 md:grid-cols-4 md:items-end">
        <div class="md:col-span-2">
          <label class="label">Titre</label>
          <input type="text" formControlName="title" class="input" placeholder="Examen de rattrapage" />
        </div>
        <div>
          <label class="label">Date et heure</label>
          <input type="datetime-local" formControlName="starts_at" class="input" />
        </div>
        <div>
          <label class="label">Durée (min)</label>
          <input type="number" formControlName="duration_min" class="input" />
        </div>
        <div class="md:col-span-4 flex justify-end">
          <button type="submit" [disabled]="createForm.invalid || creating()" class="btn-primary">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15" /></svg>
            {{ creating() ? 'Création…' : 'Créer un examen' }}
          </button>
        </div>
      </form>

      @if (error()) {
        <div class="alert-error">{{ error() }}</div>
      }

      <div class="table-wrap">
        <div class="card-header">
          <div>
            <h2 class="section-title">Tous les examens</h2>
            <p class="section-subtitle">{{ exams().length }} examen(s) enregistré(s)</p>
          </div>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Titre</th>
                <th>Date</th>
                <th>Durée</th>
                <th>Statut</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              @for (exam of exams(); track exam.id) {
                <tr>
                  <td class="font-semibold text-ink-900">{{ exam.title }}</td>
                  <td>{{ exam.starts_at | date:'short' }}</td>
                  <td>{{ exam.duration_min }} min</td>
                  <td>
                    <span class="badge-blue capitalize">{{ exam.status }}</span>
                  </td>
                  <td>
                    <div class="flex flex-wrap items-center gap-1">
                      <button (click)="allocate(exam.id)" class="btn-ghost btn-sm">Affecter</button>
                      <button (click)="loadSeatingPlan(exam.id)" class="btn-ghost btn-sm">Plan</button>
                      <button (click)="downloadCsv(exam)" class="btn-ghost btn-sm">CSV</button>
                    </div>
                  </td>
                </tr>
              } @empty {
                <tr>
                  <td colspan="5">
                    <div class="empty-state border-0">
                      <div class="empty-icon">
                        <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M9 5.25h6M7.5 3.75h9A2.25 2.25 0 0 1 18.75 6v13.5A2.25 2.25 0 0 1 16.5 21.75h-9A2.25 2.25 0 0 1 5.25 19.5V6A2.25 2.25 0 0 1 7.5 3.75Z" /></svg>
                      </div>
                      <p class="text-sm font-semibold text-ink-700">Aucun examen</p>
                      <p class="text-sm text-ink-500">Créez votre premier examen avec le formulaire ci-dessus.</p>
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </div>

      @if (activeSeatingPlan(); as plan) {
        <div class="card-pad">
          <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 class="section-title">Plan de salle — {{ plan.exam_title }}</h2>
              <p class="section-subtitle">Total : {{ plan.total_students }} étudiants affectés</p>
            </div>
            <span class="badge-blue">{{ plan.rooms.length }} salle(s)</span>
          </div>
          <div class="space-y-5">
            @for (room of plan.rooms; track room.room_id) {
              <div>
                <div class="mb-2 flex items-center gap-2">
                  <h3 class="font-semibold text-ink-800">{{ room.room_code }}</h3>
                  <span class="badge-slate">capacité {{ room.capacity }}</span>
                </div>
                <div class="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                  @for (seat of room.seats; track seat.seat_label) {
                    <div class="rounded-xl border border-ink-200 bg-ink-50/50 p-2.5">
                      <div class="text-xs font-bold text-brand-700">{{ seat.seat_label }}</div>
                      <div class="truncate text-sm text-ink-600" [title]="seat.full_name">{{ seat.full_name }}</div>
                    </div>
                  }
                </div>
              </div>
            }
          </div>
        </div>
      }
    </div>
  `,
})
export class AdminExamsComponent implements OnInit {
  private fb = inject(FormBuilder);
  private examsService = inject(ExamsService);

  exams = signal<Exam[]>([]);
  activeSeatingPlan = signal<SeatingPlan | null>(null);
  creating = signal(false);
  error = signal<string | null>(null);

  createForm = this.fb.nonNullable.group({
    title: [''],
    starts_at: [''],
    duration_min: [60],
  });

  ngOnInit(): void {
    this.loadExams();
  }

  loadExams(): void {
    this.error.set(null);
    this.examsService.listExams().subscribe({
      next: (exams) => this.exams.set(exams),
      error: () => this.error.set('Impossible de charger les examens.'),
    });
  }

  createExam(): void {
    if (this.createForm.invalid) return;
    const raw = this.createForm.getRawValue();
    if (!raw.title || !raw.starts_at) return;

    this.creating.set(true);
    this.error.set(null);
    this.examsService
      .createExam({
        title: raw.title,
        starts_at: new Date(raw.starts_at).toISOString(),
        duration_min: raw.duration_min,
        status: 'draft',
      })
      .subscribe({
        next: () => {
          this.creating.set(false);
          this.createForm.reset({ duration_min: 60 });
          this.loadExams();
        },
        error: () => {
          this.creating.set(false);
          this.error.set('Impossible de créer l\'examen.');
        },
      });
  }

  allocate(examId: string): void {
    this.error.set(null);
    this.examsService.allocate(examId).subscribe({
      next: () => this.loadSeatingPlan(examId),
      error: (err) => {
        const message = err.error?.error?.message ?? 'Impossible d\'affecter les salles.';
        this.error.set(message);
      },
    });
  }

  loadSeatingPlan(examId: string): void {
    this.error.set(null);
    this.examsService.getSeatingPlan(examId).subscribe({
      next: (plan) => this.activeSeatingPlan.set(plan),
      error: () => this.error.set('Impossible de charger le plan de salle.'),
    });
  }

  downloadCsv(exam: Exam): void {
    this.examsService.downloadAttendanceCsv(exam.id, exam.title);
  }
}
