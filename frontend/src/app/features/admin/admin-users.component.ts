/* Admin user management: list, filter, create, change role, archive/restore. */
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AdminUser, UsersService } from '../../core/services/users.service';
import { AuthService } from '../../core/services/auth.service';

const ROLES = ['admin', 'teacher', 'student', 'supervisor'] as const;

@Component({
  selector: 'app-admin-users',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Administration</p>
          <h1 class="page-title">Gestion des utilisateurs</h1>
          <p class="page-subtitle">
            Créez les comptes, ajustez les rôles et archivez les accès. Chaque action est journalisée.
          </p>
        </div>
        <span class="badge-blue" data-testid="users-count">{{ filtered().length }} compte(s)</span>
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="users-error">{{ error() }}</div>
      }
      @if (notice()) {
        <div class="alert-success" data-testid="users-notice">{{ notice() }}</div>
      }

      <div class="card mb-4">
        <div class="card-body grid grid-cols-1 gap-4 md:grid-cols-4 md:items-end">
          <div>
            <label class="label" for="user-search">Recherche</label>
            <input
              id="user-search"
              type="text"
              class="input"
              placeholder="Nom ou email…"
              [value]="search()"
              (input)="search.set($any($event.target).value)"
              data-testid="user-search"
            />
          </div>
          <div>
            <label class="label" for="user-role-filter">Rôle</label>
            <select
              id="user-role-filter"
              class="input"
              [value]="roleFilter()"
              (change)="roleFilter.set($any($event.target).value)"
              data-testid="user-role-filter"
            >
              <option value="">Tous les rôles</option>
              @for (r of roles; track r) {
                <option [value]="r">{{ r }}</option>
              }
            </select>
          </div>
          <label class="flex items-center gap-2 text-sm font-medium text-ink-700">
            <input
              type="checkbox"
              class="checkbox"
              [checked]="showArchived()"
              (change)="toggleArchived()"
              data-testid="user-archived-toggle"
            />
            Afficher les comptes archivés
          </label>
        </div>
      </div>

      <div class="table-wrap">
        @if (loading()) {
          <div class="space-y-3 p-6">
            @for (row of [1, 2, 3, 4, 5]; track row) {
              <div class="skeleton h-10 w-full"></div>
            }
          </div>
        } @else {
          <div class="table-scroll">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Nom</th>
                  <th>Email</th>
                  <th>Rôle</th>
                  <th>Groupe</th>
                  <th>Créé le</th>
                  <th>État</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                @for (user of filtered(); track user.id) {
                  <tr [class.opacity-60]="!!user.archived_at">
                    <td>
                      <span class="font-semibold text-ink-900">{{ user.full_name }}</span>
                      @if (isSelf(user)) {
                        <span class="ml-2 badge-purple">vous</span>
                      }
                    </td>
                    <td class="text-ink-500">{{ user.email }}</td>
                    <td>
                      @if (isSelf(user) || user.archived_at) {
                        <span class="badge-slate">{{ user.role }}</span>
                      } @else {
                        <select
                          class="input !py-1 !text-xs"
                          [value]="user.role"
                          (change)="changeRole(user, $any($event.target).value)"
                          [attr.data-testid]="'role-select-' + user.id"
                          [disabled]="busy()"
                        >
                          @for (r of roles; track r) {
                            <option [value]="r" [selected]="r === user.role">{{ r }}</option>
                          }
                        </select>
                      }
                    </td>
                    <td class="text-ink-500">{{ user.group_label || '—' }}</td>
                    <td class="text-ink-500">{{ user.created_at | date: 'short' }}</td>
                    <td>
                      @if (user.archived_at) {
                        <span class="badge-red"><span class="dot"></span>archivé</span>
                      } @else {
                        <span class="badge-green"><span class="dot"></span>actif</span>
                      }
                    </td>
                    <td>
                      @if (!isSelf(user)) {
                        @if (user.archived_at) {
                          <button (click)="restore(user)" [disabled]="busy()" class="btn-secondary btn-sm" [attr.data-testid]="'restore-' + user.id">
                            Restaurer
                          </button>
                        } @else {
                          <button (click)="archive(user)" [disabled]="busy()" class="btn-secondary btn-sm !text-rose-600 hover:!bg-rose-50" [attr.data-testid]="'archive-' + user.id">
                            Archiver
                          </button>
                        }
                      } @else {
                        <span class="text-xs text-ink-400">—</span>
                      }
                    </td>
                  </tr>
                } @empty {
                  <tr>
                    <td colspan="7">
                      <div class="empty-state border-0">
                        <p class="text-sm font-semibold text-ink-700">Aucun utilisateur trouvé</p>
                        <p class="text-sm text-ink-500">Ajustez la recherche ou le filtre de rôle.</p>
                      </div>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>

      <!-- Create user -->
      <div class="card mt-4" data-testid="user-create">
        <div class="card-header">
          <div>
            <h2 class="section-title">Créer un compte</h2>
            <p class="section-subtitle">Le mot de passe est haché (bcrypt) à la création ; la première connexion se fait immédiatement.</p>
          </div>
        </div>
        <form [formGroup]="createForm" (ngSubmit)="createUser()" class="card-body grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label class="label">Nom complet</label>
            <input type="text" formControlName="full_name" class="input" placeholder="Nadia Lefèvre" data-testid="user-create-name" />
          </div>
          <div>
            <label class="label">Email</label>
            <input type="email" formControlName="email" class="input" placeholder="n.lefevre@edumind.demo" data-testid="user-create-email" />
          </div>
          <div>
            <label class="label">Mot de passe</label>
            <input type="password" formControlName="password" class="input" placeholder="••••••••" data-testid="user-create-password" />
          </div>
          <div>
            <label class="label">Rôle</label>
            <select formControlName="role" class="input" data-testid="user-create-role">
              @for (r of roles; track r) {
                <option [value]="r">{{ r }}</option>
              }
            </select>
          </div>
          <div>
            <label class="label">Groupe (étudiants)</label>
            <input type="text" formControlName="group_label" class="input" placeholder="G1" />
          </div>
          <div class="flex items-end">
            <button type="submit" [disabled]="createForm.invalid || busy()" class="btn-primary w-full" data-testid="user-create-submit">
              {{ busy() ? 'Création…' : 'Créer le compte' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  `,
})
export class AdminUsersComponent implements OnInit {
  private fb = inject(FormBuilder);
  private usersService = inject(UsersService);
  private authService = inject(AuthService);

  readonly roles = ROLES;
  readonly users = signal<AdminUser[]>([]);
  readonly loading = signal(false);
  readonly busy = signal(false);
  readonly error = signal<string | null>(null);
  readonly notice = signal<string | null>(null);
  readonly search = signal('');
  readonly roleFilter = signal('');
  readonly showArchived = signal(false);

  readonly filtered = computed(() => {
    const needle = this.search().toLowerCase();
    const role = this.roleFilter();
    return this.users().filter((u) => {
      if (role && u.role !== role) return false;
      if (!this.showArchived() && u.archived_at) return false;
      return (
        !needle ||
        u.full_name.toLowerCase().includes(needle) ||
        u.email.toLowerCase().includes(needle)
      );
    });
  });

  createForm = this.fb.nonNullable.group({
    full_name: ['', Validators.required],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]],
    role: ['student'],
    group_label: [''],
  });

  ngOnInit(): void {
    this.loadUsers();
  }

  isSelf(user: AdminUser): boolean {
    return this.authService.user()?.id === user.id;
  }

  toggleArchived(): void {
    this.showArchived.update((v) => !v);
    if (this.showArchived()) {
      this.loadUsers(true);
    }
  }

  loadUsers(includeArchived = this.showArchived()): void {
    this.loading.set(true);
    this.error.set(null);
    this.usersService.listUsers(includeArchived).subscribe({
      next: (users) => {
        this.users.set(users);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Impossible de charger les utilisateurs.');
        this.loading.set(false);
      },
    });
  }

  createUser(): void {
    if (this.createForm.invalid) return;
    const raw = this.createForm.getRawValue();
    this.busy.set(true);
    this.error.set(null);
    this.notice.set(null);
    this.usersService
      .createUser({
        full_name: raw.full_name,
        email: raw.email,
        password: raw.password,
        role: raw.role,
        group_label: raw.group_label || null,
      })
      .subscribe({
        next: (user) => {
          this.busy.set(false);
          this.notice.set(`Compte créé : ${user.email} (${user.role}).`);
          this.createForm.reset({ role: 'student', full_name: '', email: '', password: '', group_label: '' });
          this.loadUsers();
        },
        error: (err) => {
          this.busy.set(false);
          this.error.set(err.error?.error?.message ?? 'La création du compte a échoué.');
        },
      });
  }

  changeRole(user: AdminUser, role: string): void {
    if (role === user.role) return;
    this.busy.set(true);
    this.error.set(null);
    this.notice.set(null);
    this.usersService.changeRole(user.id, role).subscribe({
      next: (updated) => {
        this.busy.set(false);
        this.notice.set(`Rôle de ${updated.full_name} : ${updated.role}.`);
        this.loadUsers();
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(err.error?.error?.message ?? 'Le changement de rôle a échoué.');
      },
    });
  }

  archive(user: AdminUser): void {
    this.busy.set(true);
    this.error.set(null);
    this.notice.set(null);
    this.usersService.archiveUser(user.id).subscribe({
      next: () => {
        this.busy.set(false);
        this.notice.set(`${user.full_name} archivé — ses jetons sont immédiatement refusés.`);
        this.loadUsers();
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(err.error?.error?.message ?? "L'archivage a échoué.");
      },
    });
  }

  restore(user: AdminUser): void {
    this.busy.set(true);
    this.error.set(null);
    this.notice.set(null);
    this.usersService.restoreUser(user.id).subscribe({
      next: () => {
        this.busy.set(false);
        this.notice.set(`${user.full_name} restauré.`);
        this.loadUsers();
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(err.error?.error?.message ?? 'La restauration a échoué.');
      },
    });
  }
}
