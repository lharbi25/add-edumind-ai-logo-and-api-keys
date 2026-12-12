/* Orchestrator page: submit a task, inspect the plan, approve it, follow the trace. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { AgentsService } from '../../core/services/agents.service';
import { AgentPlan, AgentPlanList } from '../../core/models/agent-plan.model';

@Component({
  selector: 'app-orchestrator',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Agents autonomes</p>
          <h1 class="page-title">Orchestrateur</h1>
          <p class="page-subtitle">
            Décrivez une intention métier : l'orchestrateur construit un plan d'étapes visible,
            puis l'exécution est soumise à validation humaine.
          </p>
        </div>
      </div>

      <form [formGroup]="requestForm" (ngSubmit)="generatePlan()" class="card p-5">
        <div>
          <label class="label">Intention (langage naturel)</label>
          <textarea
            formControlName="text"
            rows="2"
            class="input resize-none"
            placeholder="Organise l'examen de manipulation de données du 14 mars pour 120 étudiants."
          ></textarea>
        </div>

        <div class="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label class="label">Date</label>
            <input type="date" formControlName="date" class="input" />
          </div>
          <div>
            <label class="label">Heure</label>
            <input type="time" formControlName="start_time" class="input" />
          </div>
          <div>
            <label class="label">Durée (min)</label>
            <input type="number" formControlName="duration_min" class="input" />
          </div>
          <div>
            <label class="label">Étudiants</label>
            <input type="number" formControlName="student_count" class="input" />
          </div>
          <div>
            <label class="label">Cours</label>
            <input type="text" formControlName="course_id" class="input" />
          </div>
        </div>

        <div class="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 pt-4">
          <label class="flex items-center gap-2 text-sm font-medium text-ink-700">
            <input type="checkbox" formControlName="camera_required" class="checkbox" />
            Caméra obligatoire
          </label>
          <button type="submit" [disabled]="requestForm.invalid || loading()" class="btn-primary">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5M3.75 17.25h16.5" /></svg>
            {{ loading() ? 'Construction du plan...' : 'Construire le plan' }}
          </button>
        </div>
      </form>

      @if (error()) {
        <div class="alert-error" data-testid="orchestrator-error">{{ error() }}</div>
      }

      @if (plan(); as p) {
        <div class="card" data-testid="plan">
          <div class="card-header">
            <div>
              <h2 class="section-title">Plan {{ p.intent }}</h2>
              <p class="section-subtitle">{{ p.request_text }}</p>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-xs text-ink-400">Mode modèle : {{ p.llm_mode }}</span>
              <span class="badge" [ngClass]="statusClass(p.status)" data-testid="plan-status">{{ p.status }}</span>
            </div>
          </div>
          <div class="card-body">
            @if (p.attention_points.length > 0) {
              <div class="alert-warn mb-4">
                <div>
                  <h3 class="mb-1 font-semibold text-amber-900">Points d'attention</h3>
                  <ul class="list-inside list-disc space-y-0.5 text-sm text-amber-900">
                    @for (point of p.attention_points; track point) {
                      <li>{{ point }}</li>
                    }
                  </ul>
                </div>
              </div>
            }

            <div class="space-y-2" data-testid="plan-steps">
              @for (step of p.steps; track step.id) {
                <div class="border border-ink-200 rounded-xl p-3">
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="flex items-center gap-2">
                      <span class="flex h-6 w-6 items-center justify-center rounded-full bg-brand-50 text-xs font-bold text-brand-700">{{ step.id }}</span>
                      <span class="text-sm font-semibold text-ink-800">{{ step.agent }}</span>
                      <span class="text-sm text-ink-500">{{ step.action }}</span>
                    </div>
                    <div class="flex items-center gap-2 text-xs">
                      @if (step.requires_approval) {
                        <span class="badge-purple">validation requise</span>
                      }
                      @if (step.duration_ms !== null && step.duration_ms !== undefined) {
                        <span class="text-ink-400">{{ step.duration_ms }} ms</span>
                      }
                      <span class="badge" [ngClass]="statusClass(step.status)">{{ step.status }}</span>
                    </div>
                  </div>
                  <p class="mt-1 text-sm text-ink-600">{{ step.description }}</p>
                  @if (step.error) {
                    <p class="mt-1 text-sm text-red-700">
                      <span class="font-semibold">{{ step.error.code }}</span> — {{ step.error.message }}
                    </p>
                  }
                  @if (step.output) {
                    <details class="mt-2">
                      <summary class="cursor-pointer text-xs font-medium text-brand-700">Sortie de l'agent</summary>
                      <pre class="code-block mt-1 max-h-48 overflow-auto">{{ format(step.output) }}</pre>
                    </details>
                  }
                </div>
              }
            </div>

            @if (p.status === 'awaiting_approval') {
              <div class="mt-4 border-t border-ink-100 pt-4">
                <label class="label">Commentaire de validation</label>
                <input
                  type="text"
                  [value]="comment()"
                  (input)="comment.set($any($event.target).value)"
                  class="input mb-3"
                  placeholder="Décision administrative et remarques"
                />
                <div class="flex flex-wrap gap-2">
                  <button (click)="approve('approve')" [disabled]="busy()" class="btn-success" data-testid="approve-button">
                    <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="m4.5 12.75 6 6 9-13.5" /></svg>
                    Approuver le plan
                  </button>
                  <button (click)="approve('reject')" [disabled]="busy()" class="btn-secondary" data-testid="reject-button">
                    Refuser
                  </button>
                </div>
              </div>
            }

            @if (p.status === 'approved') {
              <div class="mt-4 border-t border-ink-100 pt-4">
                <button (click)="execute()" [disabled]="busy()" class="btn-primary" data-testid="execute-button">
                  <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.347a1.125 1.125 0 0 1 0 1.972l-11.54 6.347a1.125 1.125 0 0 1-1.667-.986V5.653Z" /></svg>
                  Exécuter le plan
                </button>
                <p class="mt-2 text-sm text-ink-500">
                  Les étapes d'écriture réservent les salles, appliquent le plan de salle et ouvrent les sessions de surveillance.
                </p>
              </div>
            }
          </div>
        </div>

        <div class="card" data-testid="plan-trace">
          <div class="card-header">
            <h2 class="section-title">Trace d'exécution</h2>
          </div>
          <div class="card-body">
            <ol class="space-y-1 text-sm">
              @for (event of p.trace; track $index) {
                <li class="flex gap-2">
                  <span class="font-mono text-xs text-ink-400">{{ event.at | date: 'HH:mm:ss' }}</span>
                  <span class="font-medium text-ink-800">{{ event.event }}</span>
                  @if (event.step_id) {
                    <span class="text-ink-500">étape {{ event.step_id }} · {{ event.agent }}</span>
                  }
                </li>
              }
            </ol>
          </div>
        </div>
      }

      <!-- Plan history -->
      <div class="card" data-testid="plan-history">
        <div class="card-header">
          <div>
            <h2 class="section-title">Historique des plans</h2>
            <p class="section-subtitle">{{ plansTotal() }} plan(s) — cliquez pour rouvrir un plan et sa trace.</p>
          </div>
          <button (click)="loadPlans()" [disabled]="plansLoading()" class="btn-secondary btn-sm">
            {{ plansLoading() ? 'Chargement…' : 'Rafraîchir' }}
          </button>
        </div>
        <div class="card-body">
          @if (plansLoading()) {
            <div class="space-y-3">
              @for (row of [1, 2, 3]; track row) {
                <div class="skeleton h-10 w-full"></div>
              }
            </div>
          } @else if (plans().length) {
            <div class="table-scroll">
              <table class="data-table">
                <thead>
                  <tr><th>Intention</th><th>Statut</th><th>Créé le</th><th>Étapes</th><th></th></tr>
                </thead>
                <tbody>
                  @for (p of plans(); track p.plan_id) {
                    <tr [class.bg-brand-50]="plan()?.plan_id === p.plan_id">
                      <td class="font-semibold text-ink-900">{{ p.intent }}</td>
                      <td><span class="badge" [ngClass]="statusClass(p.status)">{{ p.status }}</span></td>
                      <td class="text-ink-500">{{ p.created_at | date: 'short' }}</td>
                      <td class="text-ink-500">{{ p.steps.length }}</td>
                      <td>
                        <button (click)="openPlan(p.plan_id)" class="btn-secondary btn-sm" [attr.data-testid]="'open-plan-' + p.plan_id">Ouvrir</button>
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="empty-state">
              <p class="text-sm font-semibold text-ink-700">Aucun plan enregistré</p>
              <p class="text-sm text-ink-500">Construisez un premier plan avec le formulaire ci-dessus.</p>
            </div>
          }
          @if (plansError()) {
            <div class="alert-error mt-3">{{ plansError() }}</div>
          }
        </div>
      </div>
    </div>
  `,
})
export class OrchestratorComponent implements OnInit {
  private fb = inject(FormBuilder);
  private agentsService = inject(AgentsService);

  plan = signal<AgentPlan | null>(null);
  plans = signal<AgentPlan[]>([]);
  plansTotal = signal(0);
  plansLoading = signal(false);
  plansError = signal<string | null>(null);
  loading = signal(false);
  busy = signal(false);
  error = signal<string | null>(null);
  comment = signal('');

  requestForm = this.fb.nonNullable.group({
    text: ['Organise l\'examen de manipulation de données du 14 mars pour 120 étudiants.'],
    date: ['2027-03-14'],
    start_time: ['08:00'],
    duration_min: [120],
    student_count: [120],
    course_id: ['DB201'],
    camera_required: [true],
  });

  ngOnInit(): void {
    this.loadPlans();
  }

  loadPlans(): void {
    this.plansLoading.set(true);
    this.plansError.set(null);
    this.agentsService.listPlans().subscribe({
      next: (result: AgentPlanList) => {
        this.plans.set(result.items);
        this.plansTotal.set(result.total);
        this.plansLoading.set(false);
      },
      error: () => {
        this.plansError.set("Impossible de charger l'historique des plans.");
        this.plansLoading.set(false);
      },
    });
  }

  openPlan(planId: string): void {
    this.agentsService.getPlan(planId).subscribe({
      next: (plan) => this.plan.set(plan),
      error: (err) =>
        this.error.set(err.error?.error?.message ?? 'Plan introuvable.'),
    });
  }

  generatePlan(): void {
    if (this.requestForm.invalid) return;
    const raw = this.requestForm.getRawValue();

    this.loading.set(true);
    this.error.set(null);

    this.agentsService
      .createPlan({
        text: raw.text,
        payload: {
          date: raw.date,
          start_time: raw.start_time,
          duration_min: raw.duration_min,
          student_count: raw.student_count,
          course_id: raw.course_id,
          camera_required: raw.camera_required,
          min_capacity: 30,
        },
      })
      .subscribe({
        next: (plan) => {
          this.plan.set(plan);
          this.loading.set(false);
        },
        error: (err) => {
          this.loading.set(false);
          this.error.set(
            err.error?.error?.message ?? 'Impossible de construire le plan.'
          );
        },
      });
  }

  approve(decision: 'approve' | 'reject'): void {
    const current = this.plan();
    if (!current) return;

    this.busy.set(true);
    this.error.set(null);
    this.agentsService
      .approve(current.plan_id, { decision, comment: this.comment() })
      .subscribe({
        next: (plan) => {
          this.plan.set(plan);
          this.busy.set(false);
          this.loadPlans();
        },
        error: (err) => {
          this.busy.set(false);
          this.error.set(err.error?.error?.message ?? 'Décision impossible à enregistrer.');
        },
      });
  }

  execute(): void {
    const current = this.plan();
    if (!current) return;

    this.busy.set(true);
    this.error.set(null);
    this.agentsService.execute(current.plan_id).subscribe({
      next: (plan) => {
        this.plan.set(plan);
        this.busy.set(false);
        this.loadPlans();
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(err.error?.error?.message ?? 'Exécution impossible.');
      },
    });
  }

  format(output: Record<string, unknown>): string {
    return JSON.stringify(output, null, 2);
  }

  statusClass(status: string): string {
    switch (status) {
      case 'succeeded':
      case 'completed':
      case 'approved':
        return 'badge-green';
      case 'failed':
      case 'rejected':
        return 'badge-red';
      case 'running':
      case 'executing':
        return 'badge-blue';
      case 'skipped':
      case 'cancelled':
        return 'badge-amber';
      case 'awaiting_approval':
        return 'badge-purple';
      default:
        return 'badge-slate';
    }
  }
}
