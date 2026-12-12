import { Component, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

interface DemoAccount {
  label: string;
  role: string;
  email: string;
  password: string;
  icon: string;
}

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  template: `
    <div class="app-bg flex min-h-screen">
      <!-- Brand panel -->
      <aside class="grid-paper-dark relative hidden w-[48%] max-w-2xl flex-col justify-between overflow-hidden bg-brand-950 p-12 text-brand-50 lg:flex">
        <div class="relative flex items-center gap-4">
          <img src="edumind-logo.jpeg" alt="EduMind AI" width="1536" height="1024" class="h-20 w-auto rounded-lg bg-black object-contain" />
          <p class="font-mono text-[0.7rem] uppercase tracking-[0.16em] text-brand-300">Plateforme éducative</p>
        </div>

        <div class="relative animate-fade-up">
          <h2 class="max-w-lg text-balance font-display text-5xl font-extrabold leading-[1.05] text-white">
            Des examens <span class="relative whitespace-nowrap text-brand-950"><span class="absolute inset-x-[-0.15em] bottom-[0.06em] top-[0.18em] -rotate-1 rounded-sm bg-marker-300" aria-hidden="true"></span><span class="relative">bien notés</span></span>, du sujet à la copie.
          </h2>
          <p class="mt-5 max-w-md text-pretty text-base leading-relaxed text-brand-100/80">
            Planification, surveillance, tutorat IA et analyse réunis dans un seul espace — pour administrateurs, enseignants et étudiants.
          </p>

          <!-- Exam sheet -->
          <div class="mt-10 max-w-md -rotate-1 rounded-2xl bg-ink-50 p-6 text-ink-800 shadow-[8px_8px_0_0_rgba(255,224,102,0.9)]">
            <div class="flex items-center justify-between border-b border-dashed border-ink-300 pb-3">
              <p class="font-mono text-[0.7rem] uppercase tracking-[0.16em] text-ink-500">Copie n° 042 — Session</p>
              <span class="rounded-md border-2 border-rose-500 px-2 py-0.5 font-display text-lg font-extrabold leading-none text-rose-600 rotate-6">18/20</span>
            </div>
            <ul class="mt-4 flex flex-col gap-3">
              @for (feature of features; track feature.title) {
                <li class="flex items-start gap-3">
                  <span class="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border-2 border-brand-700 text-brand-700">
                    <svg class="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3.5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="m4.5 12.75 6 6 9-13.5" /></svg>
                  </span>
                  <div>
                    <p class="text-sm font-bold text-ink-900">{{ feature.title }}</p>
                    <p class="text-xs leading-relaxed text-ink-500">{{ feature.description }}</p>
                  </div>
                </li>
              }
            </ul>
          </div>
        </div>

        <p class="relative font-mono text-[0.7rem] uppercase tracking-[0.16em] text-brand-300/70">Tuteur IA propulsé par Ollama</p>
      </aside>

      <!-- Form panel -->
      <main class="flex w-full flex-1 items-center justify-center px-5 py-10 sm:px-8">
        <div class="w-full max-w-[26rem] animate-fade-up">
          <div class="mb-8 flex items-center gap-3 lg:hidden">
            <img src="edumind-logo.jpeg" alt="EduMind AI" width="1536" height="1024" class="h-16 w-auto rounded-lg bg-black object-contain" />
          </div>

          <p class="eyebrow">Bienvenue</p>
          <h1 class="text-balance font-display text-[2rem] font-extrabold leading-tight text-ink-900">Connexion à votre <span class="highlight">espace</span></h1>
          <p class="mt-2 text-sm text-ink-500">Accédez à votre tableau de bord selon votre rôle.</p>

          <div class="card mt-7 p-6 sm:p-7">
            <form [formGroup]="loginForm" (ngSubmit)="onSubmit()" class="space-y-4">
              <div>
                <label class="label" for="email">Adresse e-mail</label>
                <div class="relative">
                  <svg class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 0 1-2.25 2.25h-15a2.25 2.25 0 0 1-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0 0 19.5 4.5h-15a2.25 2.25 0 0 0-2.25 2.25m19.5 0v.243a2.25 2.25 0 0 1-1.07 1.916l-7.5 4.615a2.25 2.25 0 0 1-2.36 0L3.32 8.91a2.25 2.25 0 0 1-1.07-1.916V6.75" /></svg>
                  <input id="email" type="email" formControlName="email" class="input pl-10" placeholder="vous@edumind.demo" autocomplete="email" />
                </div>
              </div>
              <div>
                <label class="label" for="password">Mot de passe</label>
                <div class="relative">
                  <svg class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M16.5 10.5V6.75a4.5 4.5 0 1 0-9 0v3.75m-.75 11.25h10.5a2.25 2.25 0 0 0 2.25-2.25v-6.75a2.25 2.25 0 0 0-2.25-2.25H6.75a2.25 2.25 0 0 0-2.25 2.25v6.75a2.25 2.25 0 0 0 2.25 2.25Z" /></svg>
                  <input id="password" [type]="showPassword() ? 'text' : 'password'" formControlName="password" class="input px-10" placeholder="Votre mot de passe" autocomplete="current-password" />
                  <button type="button" (click)="showPassword.set(!showPassword())" class="absolute right-3 top-1/2 -translate-y-1/2 text-ink-400 transition hover:text-ink-700" [attr.aria-label]="showPassword() ? 'Masquer le mot de passe' : 'Afficher le mot de passe'">
                    @if (showPassword()) {
                      <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M3.98 8.223A10.477 10.477 0 0 0 1.934 12C3.226 16.338 7.244 19.5 12 19.5c.993 0 1.953-.138 2.863-.395M6.228 6.228A10.451 10.451 0 0 1 12 4.5c4.756 0 8.773 3.162 10.065 7.498a10.522 10.522 0 0 1-4.293 5.774M6.228 6.228 3 3m3.228 3.228 3.65 3.65m7.894 7.894L21 21m-3.228-3.228-3.65-3.65m0 0a3 3 0 1 0-4.243-4.243m4.243 4.243L9.879 9.879" /></svg>
                    } @else {
                      <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 0 1 0-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178Z" /><path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z" /></svg>
                    }
                  </button>
                </div>
              </div>

              @if (error()) {
                <div class="alert-error">
                  <svg class="h-4 w-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z" /></svg>
                  <span>{{ error() }}</span>
                </div>
              }

              <button type="submit" [disabled]="loginForm.invalid || loading()" class="btn-primary w-full !py-3">
                @if (loading()) {
                  <svg class="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 0 1 8-8V0C5.373 0 0 5.373 0 12h4Z"></path></svg>
                  <span>Connexion en cours…</span>
                } @else {
                  <span>Se connecter</span>
                  <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5 21 12m0 0-7.5 7.5M21 12H3" /></svg>
                }
              </button>
            </form>

            <div class="mt-6 border-t border-ink-100 pt-5">
              <p class="mb-3 text-[0.7rem] font-bold uppercase tracking-wider text-ink-400">Comptes de démonstration</p>
              <div class="grid grid-cols-1 gap-2">
                @for (account of demoAccounts; track account.email) {
                  <button
                    type="button"
                    (click)="fillDemo(account.email, account.password)"
                    class="group flex items-center justify-between gap-2 rounded-xl border border-ink-100 bg-ink-50/60 px-3 py-2.5 text-left transition hover:border-brand-200 hover:bg-brand-50"
                  >
                    <span class="flex items-center gap-2.5">
                      <span class="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-brand-600 shadow-sm">
                        @switch (account.icon) {
                          @case ('shield') { <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12.75 11.25 15 15 9.75m-3-7.036A11.959 11.959 0 0 1 3.598 6 11.99 11.99 0 0 0 3 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751A11.959 11.959 0 0 1 12 2.714Z" /></svg> }
                          @case ('book') { <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25" /></svg> }
                          @case ('cap') { <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M4.26 10.147a60.438 60.438 0 0 0-.491 6.347A48.62 48.62 0 0 1 12 20.904a48.62 48.62 0 0 1 8.232-4.41 60.46 60.46 0 0 0-.491-6.347m-15.482 0a50.636 50.636 0 0 0-2.658-.813A59.906 59.906 0 0 1 12 3.493a59.903 59.903 0 0 1 10.399 5.84c-.896.248-1.783.52-2.658.814m-15.482 0A50.717 50.717 0 0 1 12 13.489a50.702 50.702 0 0 1 7.74-3.342" /></svg> }
                        }
                      </span>
                      <span class="min-w-0">
                        <span class="block text-sm font-semibold text-ink-800 group-hover:text-brand-700">{{ account.label }}</span>
                        <span class="block truncate text-xs text-ink-400">{{ account.email }}</span>
                      </span>
                    </span>
                    <span class="text-xs font-semibold text-ink-400 transition group-hover:text-brand-600">Utiliser</span>
                  </button>
                }
              </div>
            </div>
          </div>

          <p class="mt-6 text-center text-xs text-ink-400">
            Prototype de démonstration — aucun identifiant réel n'est requis.
          </p>
        </div>
      </main>
    </div>
  `,
})
export class LoginComponent {
  private fb = inject(FormBuilder);
  private authService = inject(AuthService);
  private router = inject(Router);

  loginForm = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', Validators.required],
  });

  loading = signal(false);
  error = signal<string | null>(null);
  showPassword = signal(false);

  readonly features = [
    { title: 'Planification assistée', description: 'L’orchestrateur propose un plan validé par un humain.' },
    { title: 'Surveillance éthique', description: 'Des signaux non biométriques, décidés par un superviseur.' },
    { title: 'Tutorat socratique', description: 'Un accompagnement ancré dans les supports du cours.' },
  ];

  readonly demoAccounts: DemoAccount[] = [
    { label: 'Administrateur', role: 'admin', email: 'admin@edumind.demo', password: 'demo-admin-48', icon: 'shield' },
    { label: 'Enseignant', role: 'teacher', email: 'teacher@edumind.demo', password: 'demo-teacher-48', icon: 'book' },
    { label: 'Étudiant', role: 'student', email: 'student@edumind.demo', password: 'demo-student-48', icon: 'cap' },
  ];

  fillDemo(email: string, password: string): void {
    this.loginForm.patchValue({ email, password });
    this.error.set(null);
  }

  onSubmit(): void {
    if (this.loginForm.invalid) return;

    this.loading.set(true);
    this.error.set(null);

    const { email, password } = this.loginForm.getRawValue();

    this.authService.login({ email, password }).subscribe({
      next: (user) => {
        this.router.navigate([this.roleHome(user.role)]);
      },
      error: (err) => {
        this.loading.set(false);
        this.error.set(err.error?.error?.message ?? 'Échec de la connexion.');
      },
    });
  }

  private roleHome(role?: string): string {
    switch (role) {
      case 'admin':
        return '/admin';
      case 'teacher':
        return '/teacher';
      case 'student':
        return '/student';
      case 'supervisor':
        return '/supervisor';
      default:
        return '/login';
    }
  }
}
