/* Admin dashboard shell with links to the management pages. */
import { Component, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-admin-dashboard',
  standalone: true,
  imports: [CommonModule, RouterModule],
  template: `
    @if (childActive()) {
      <div class="page-wrap !pb-0">
        <a routerLink="/admin" class="inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-ink-600 transition hover:text-brand-700">
          <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M10.5 19.5 3 12m0 0 7.5-7.5M3 12h18" /></svg>
          Retour au tableau de bord
        </a>
      </div>
    }

    <div class="page-wrap" [hidden]="childActive()">
      <div class="page-header">
        <div>
          <p class="eyebrow">Administration</p>
          <h1 class="page-title">Tableau de bord</h1>
          <p class="page-subtitle">Bienvenue, {{ user()?.full_name }}. Pilotez les examens, les salles et la surveillance.</p>
        </div>
        <div class="hidden items-center gap-2 rounded-xl border border-ink-200 bg-white px-4 py-2 text-sm text-ink-600 shadow-soft md:flex">
          <span class="dot bg-mint-500"></span>
          Système opérationnel
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <a routerLink="/admin/rooms" class="stat-card group">
          <div class="stat-icon">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21" /></svg>
          </div>
          <div>
            <div class="font-bold text-ink-900 transition group-hover:text-brand-700">Salles</div>
            <p class="stat-label">Capacité, bâtiment et disponibilité en temps réel.</p>
          </div>
        </a>

        <a routerLink="/admin/exams" class="stat-card group">
          <div class="stat-icon !bg-amber-50 !text-amber-600">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 5.25h6M7.5 3.75h9A2.25 2.25 0 0 1 18.75 6v13.5A2.25 2.25 0 0 1 16.5 21.75h-9A2.25 2.25 0 0 1 5.25 19.5V6A2.25 2.25 0 0 1 7.5 3.75Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6M9 16.5h6" /></svg>
          </div>
          <div>
            <div class="font-bold text-ink-900 transition group-hover:text-brand-700">Examens</div>
            <p class="stat-label">Créer, affecter les étudiants et exporter le plan.</p>
          </div>
        </a>

        <a routerLink="/admin/proctoring" class="stat-card group">
          <div class="stat-icon !bg-rose-50 !text-rose-600">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 0 1 0-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z" /></svg>
          </div>
          <div>
            <div class="font-bold text-ink-900 transition group-hover:text-brand-700">Surveillance</div>
            <p class="stat-label">Incidents en attente et décision humaine.</p>
          </div>
        </a>

        <a routerLink="/admin/audit" class="stat-card group">
          <div class="stat-icon !bg-ink-100 !text-ink-600">
            <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /></svg>
          </div>
          <div>
            <div class="font-bold text-ink-900 transition group-hover:text-brand-700">Journal d'audit</div>
            <p class="stat-label">Trace complète des actions, en ajout seul.</p>
          </div>
        </a>
      </div>

      <a routerLink="/orchestrator" class="card-pad card-hover group flex flex-col gap-4 border-l-4 !border-l-brand-500 md:flex-row md:items-center md:justify-between">
        <div class="flex items-start gap-4">
          <div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white shadow-glow">
            <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09ZM18.259 8.715 18 9.75l-.259-1.035a3.375 3.375 0 0 0-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 0 0 2.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 0 0 2.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 0 0-2.456 2.456Z" /></svg>
          </div>
          <div>
            <h2 class="text-lg font-bold text-ink-900 transition group-hover:text-brand-700">Orchestrateur IA</h2>
            <p class="mt-1 text-sm text-ink-500">Planifiez un examen en langage naturel : plan visible, validation humaine, exécution tracée.</p>
          </div>
        </div>
        <span class="btn-primary shrink-0">Ouvrir <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5 21 12m0 0-7.5 7.5M21 12H3" /></svg></span>
      </a>
    </div>

    <router-outlet (activate)="onChildActivate()" (deactivate)="childActive.set(false)"></router-outlet>
  `,
})
export class AdminDashboardComponent {
  private authService = inject(AuthService);
  user = this.authService.user;
  childActive = signal(false);

  onChildActivate(): void {
    this.childActive.set(true);
    window.scrollTo({ top: 0 });
  }
}
