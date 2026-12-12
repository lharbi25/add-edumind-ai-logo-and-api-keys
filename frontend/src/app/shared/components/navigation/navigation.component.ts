import { Component, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { AuthService } from '../../../core/services/auth.service';

type Role = 'admin' | 'teacher' | 'student' | 'supervisor';

interface NavItem {
  label: string;
  path: string;
  icon: string;
  exact?: boolean;
}

interface NavGroup {
  label: string;
  items: NavItem[];
}

@Component({
  selector: 'app-navigation',
  standalone: true,
  imports: [CommonModule, RouterModule],
  template: `
    @if (authService.isAuthenticated()) {
      <!-- Desktop sidebar -->
      <aside class="grid-paper-dark fixed inset-y-0 left-0 z-30 hidden w-72 flex-col bg-brand-950 text-brand-50 lg:flex">
        <div class="flex h-20 shrink-0 items-center gap-2.5 border-b border-white/10 px-5">
          <a routerLink="/" class="flex items-center gap-2.5">
  <img src="edumind-logo.jpeg" alt="EduMind AI" width="1536" height="1024" class="h-14 w-auto rounded-lg bg-black object-contain" />
          </a>
        </div>

        <nav class="flex-1 overflow-y-auto px-3 pb-4">
          @for (group of groups(); track group.label) {
            <p class="nav-section-label">{{ group.label }}</p>
            <div class="space-y-1">
              @for (item of group.items; track item.path) {
                <a
                  [routerLink]="item.path"
                  [routerLinkActiveOptions]="{ exact: item.exact ?? false }"
                  routerLinkActive="nav-link-active"
                  class="nav-link group"
                >
                  <svg class="nav-icon" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7">
                    @switch (item.icon) {
                      @case ('home') { <path stroke-linecap="round" stroke-linejoin="round" d="M2.25 12l8.954-8.955c.44-.439 1.152-.439 1.591 0L21.75 12M4.5 9.75v10.125c0 .621.504 1.125 1.125 1.125H9.75v-4.875c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125V21h4.125c.621 0 1.125-.504 1.125-1.125V9.75" /> }
                      @case ('sparkles') { <path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09ZM18.259 8.715 18 9.75l-.259-1.035a3.375 3.375 0 0 0-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 0 0 2.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 0 0 2.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 0 0-2.456 2.456Z" /> }
                      @case ('eye') { <path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 0 1 0-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z" /> }
                      @case ('building') { <path stroke-linecap="round" stroke-linejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21" /> }
                      @case ('clipboard') { <path stroke-linecap="round" stroke-linejoin="round" d="M9 5.25h6M7.5 3.75h9A2.25 2.25 0 0 1 18.75 6v13.5A2.25 2.25 0 0 1 16.5 21.75h-9A2.25 2.25 0 0 1 5.25 19.5V6A2.25 2.25 0 0 1 7.5 3.75Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6M9 16.5h6" /> }
                      @case ('clock') { <path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /> }
                      @case ('chart') { <path stroke-linecap="round" stroke-linejoin="round" d="M3 3v18h18M7.5 15.75V12m4.5 3.75V7.5m4.5 8.25V10.5" /> }
                      @case ('book') { <path stroke-linecap="round" stroke-linejoin="round" d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" /> }
                      @case ('users') { <path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 0 0 2.625.372 9.337 9.337 0 0 0 4.121-.952 4.125 4.125 0 0 0-7.533-2.493M15 19.128v-.003c0-1.113-.285-2.16-.786-3.07M15 19.128v.106A12.318 12.318 0 0 1 8.624 21c-2.331 0-4.512-.645-6.374-1.766l-.001-.109a6.375 6.375 0 0 1 11.964-3.07M12 6.375a3.375 3.375 0 1 1-6.75 0 3.375 3.375 0 0 1 6.75 0Zm8.25 2.25a2.625 2.625 0 1 1-5.25 0 2.625 2.625 0 0 1 5.25 0Z" /> }
                      @case ('search') { <path stroke-linecap="round" stroke-linejoin="round" d="m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z" /> }
                      @case ('chat') { <path stroke-linecap="round" stroke-linejoin="round" d="M8 10.5h8M8 14h5m-9 6.75V6.75A2.25 2.25 0 0 1 6.25 4.5h11.5A2.25 2.25 0 0 1 20 6.75v8.5a2.25 2.25 0 0 1-2.25 2.25H10.5l-5.25 3.75Z" /> }
                    }
                  </svg>
                  <span class="truncate">{{ item.label }}</span>
                </a>
              }
            </div>
          }
        </nav>

        @if (authService.user(); as u) {
          <div class="mt-auto border-t border-white/10 p-3">
            <div class="flex items-center gap-3 rounded-xl bg-white/5 p-3">
              <div class="avatar">{{ u.full_name.charAt(0) }}</div>
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-bold text-white">{{ u.full_name }}</p>
                <p class="truncate font-mono text-[0.7rem] uppercase tracking-wider text-brand-300">{{ roleLabel(u.role) }}</p>
              </div>
            </div>
            <button
              (click)="authService.logout()"
              class="mt-2 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold text-brand-200 transition hover:bg-rose-500/15 hover:text-rose-200"
            >
              <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M15.75 9V5.25A2.25 2.25 0 0 0 13.5 3h-6a2.25 2.25 0 0 0-2.25 2.25v13.5A2.25 2.25 0 0 0 7.5 21h6a2.25 2.25 0 0 0 2.25-2.25V15m3 0 3-3m0 0-3-3m3 3H9" /></svg>
              <span>Déconnexion</span>
            </button>
          </div>
        }
      </aside>

      <!-- Mobile header -->
      <header class="sticky top-0 z-40 flex h-16 items-center justify-between border-b border-white/10 bg-brand-950 px-4 lg:hidden">
        <button type="button" (click)="mobileOpen.set(true)" class="btn-icon" aria-label="Ouvrir le menu">
          <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5" /></svg>
        </button>
        <a routerLink="/" class="flex items-center gap-2">
  <img src="edumind-logo.jpeg" alt="EduMind AI" width="1536" height="1024" class="h-10 w-auto rounded-lg bg-black object-contain" />
        </a>
        @if (authService.user(); as u) {
          <div class="avatar h-9 w-9 text-xs">{{ u.full_name.charAt(0) }}</div>
        }
      </header>

      <!-- Mobile drawer -->
      @if (mobileOpen()) {
        <div class="fixed inset-0 z-50 lg:hidden">
          <div class="absolute inset-0 bg-ink-900/40 backdrop-blur-sm" (click)="mobileOpen.set(false)"></div>
          <div class="grid-paper-dark absolute inset-y-0 left-0 flex w-80 max-w-[85%] flex-col bg-brand-950 text-brand-50 shadow-2xl animate-scale-in">
            <div class="flex h-16 items-center justify-between border-b border-white/10 px-5">
              <img src="edumind-logo.jpeg" alt="EduMind AI" width="1536" height="1024" class="h-11 w-auto rounded-lg bg-black object-contain" />
              <button type="button" (click)="mobileOpen.set(false)" class="btn-icon" aria-label="Fermer le menu">
                <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18 18 6M6 6l12 12" /></svg>
              </button>
            </div>
            <nav class="flex-1 overflow-y-auto px-3 pb-4">
              @for (group of groups(); track group.label) {
                <p class="nav-section-label">{{ group.label }}</p>
                <div class="space-y-1">
                  @for (item of group.items; track item.path) {
                    <a
                      [routerLink]="item.path"
                      [routerLinkActiveOptions]="{ exact: item.exact ?? false }"
                      routerLinkActive="nav-link-active"
                      class="nav-link group"
                      (click)="mobileOpen.set(false)"
                    >
                      <svg class="nav-icon" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7">
                        @switch (item.icon) {
                          @case ('home') { <path stroke-linecap="round" stroke-linejoin="round" d="M2.25 12l8.954-8.955c.44-.439 1.152-.439 1.591 0L21.75 12M4.5 9.75v10.125c0 .621.504 1.125 1.125 1.125H9.75v-4.875c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125V21h4.125c.621 0 1.125-.504 1.125-1.125V9.75" /> }
                          @case ('sparkles') { <path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09ZM18.259 8.715 18 9.75l-.259-1.035a3.375 3.375 0 0 0-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 0 0 2.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 0 0 2.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 0 0-2.456 2.456Z" /> }
                          @case ('eye') { <path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 0 1 0-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z" /> }
                          @case ('building') { <path stroke-linecap="round" stroke-linejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21" /> }
                          @case ('clipboard') { <path stroke-linecap="round" stroke-linejoin="round" d="M9 5.25h6M7.5 3.75h9A2.25 2.25 0 0 1 18.75 6v13.5A2.25 2.25 0 0 1 16.5 21.75h-9A2.25 2.25 0 0 1 5.25 19.5V6A2.25 2.25 0 0 1 7.5 3.75Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6M9 16.5h6" /> }
                          @case ('clock') { <path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /> }
                          @case ('chart') { <path stroke-linecap="round" stroke-linejoin="round" d="M3 3v18h18M7.5 15.75V12m4.5 3.75V7.5m4.5 8.25V10.5" /> }
                          @case ('book') { <path stroke-linecap="round" stroke-linejoin="round" d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" /> }
                          @case ('users') { <path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 0 0 2.625.372 9.337 9.337 0 0 0 4.121-.952 4.125 4.125 0 0 0-7.533-2.493M15 19.128v-.003c0-1.113-.285-2.16-.786-3.07M15 19.128v.106A12.318 12.318 0 0 1 8.624 21c-2.331 0-4.512-.645-6.374-1.766l-.001-.109a6.375 6.375 0 0 1 11.964-3.07M12 6.375a3.375 3.375 0 1 1-6.75 0 3.375 3.375 0 0 1 6.75 0Zm8.25 2.25a2.625 2.625 0 1 1-5.25 0 2.625 2.625 0 0 1 5.25 0Z" /> }
                          @case ('search') { <path stroke-linecap="round" stroke-linejoin="round" d="m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z" /> }
                          @case ('chat') { <path stroke-linecap="round" stroke-linejoin="round" d="M8 10.5h8M8 14h5m-9 6.75V6.75A2.25 2.25 0 0 1 6.25 4.5h11.5A2.25 2.25 0 0 1 20 6.75v8.5a2.25 2.25 0 0 1-2.25 2.25H10.5l-5.25 3.75Z" /> }
                        }
                      </svg>
                      <span class="truncate">{{ item.label }}</span>
                    </a>
                  }
                </div>
              }
            </nav>
            @if (authService.user(); as u) {
              <div class="border-t border-white/10 p-3">
                <div class="mb-2 flex items-center gap-3 rounded-xl bg-white/5 p-3">
                  <div class="avatar">{{ u.full_name.charAt(0) }}</div>
                  <div class="min-w-0">
                    <p class="truncate text-sm font-bold text-white">{{ u.full_name }}</p>
                    <p class="truncate font-mono text-[0.7rem] uppercase tracking-wider text-brand-300">{{ roleLabel(u.role) }}</p>
                  </div>
                </div>
                <button (click)="authService.logout()" class="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold text-brand-200 transition hover:bg-rose-500/15 hover:text-rose-200">
                  <svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M15.75 9V5.25A2.25 2.25 0 0 0 13.5 3h-6a2.25 2.25 0 0 0-2.25 2.25v13.5A2.25 2.25 0 0 0 7.5 21h6a2.25 2.25 0 0 0 2.25-2.25V15m3 0 3-3m0 0-3-3m3 3H9" /></svg>
                  <span>Déconnexion</span>
                </button>
              </div>
            }
          </div>
        </div>
      }
    }
  `,
})
export class NavigationComponent {
  readonly authService = inject(AuthService);
  readonly mobileOpen = signal(false);

  private readonly homeByRole: Record<Role, string> = {
    admin: '/admin',
    teacher: '/teacher',
    student: '/student',
    supervisor: '/supervisor',
  };

  readonly groups = computed<NavGroup[]>(() => {
    const role = this.authService.user()?.role as Role | undefined;
    if (!role) return [];

    const groups: NavGroup[] = [
      {
        label: "Vue d'ensemble",
        items: [{ label: 'Tableau de bord', path: this.homeByRole[role], icon: 'home', exact: true }],
      },
    ];

    const examItems: NavItem[] = [];
    if (role === 'admin' || role === 'teacher') {
      examItems.push(
        { label: 'Orchestrateur IA', path: '/orchestrator', icon: 'sparkles' },
        { label: 'Surveillance', path: '/proctoring', icon: 'eye' }
      );
    }
    if (role === 'admin') {
      examItems.push(
        { label: 'Salles', path: '/admin/rooms', icon: 'building' },
        { label: 'Examens', path: '/admin/exams', icon: 'clipboard' },
        { label: "Journal d'audit", path: '/admin/audit', icon: 'clock' }
      );
    }
    if (examItems.length) groups.push({ label: 'Examens & surveillance', items: examItems });

    const pedagogy: NavItem[] = [];
    if (role === 'supervisor' || role === 'admin') {
      pedagogy.push({ label: 'Supervision', path: '/supervisor', icon: 'chart' });
    }
    if (role === 'teacher' || role === 'admin') {
      pedagogy.push(
        { label: 'Base de cours', path: '/teacher/knowledge', icon: 'book' },
        { label: 'Questions', path: '/teacher/questions', icon: 'list' },
        { label: 'Assistants', path: '/teacher/assistants', icon: 'users' }
      );
    }
    if (role === 'student') {
      pedagogy.push(
        { label: 'Connaissances', path: '/student/knowledge', icon: 'search' },
        { label: 'Tuteur IA', path: '/student/tutor', icon: 'chat' }
      );
    }
    if (pedagogy.length) groups.push({ label: 'Pédagogie', items: pedagogy });

    if (role === 'admin') {
      groups.push({
        label: 'Administration',
        items: [{ label: 'Utilisateurs', path: '/admin/users', icon: 'users' }],
      });
    }

    return groups;
  });

  roleLabel(role: string): string {
    switch (role) {
      case 'admin':
        return 'Administrateur';
      case 'teacher':
        return 'Enseignant';
      case 'student':
        return 'Étudiant';
      case 'supervisor':
        return 'Superviseur';
      default:
        return role;
    }
  }
}
