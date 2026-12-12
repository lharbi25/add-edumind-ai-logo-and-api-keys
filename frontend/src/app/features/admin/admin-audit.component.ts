/* Admin audit log viewer: append-only trail of every business action. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { DatePipe } from '@angular/common';
import { AuditService, AuditEntry } from '../../core/services/audit.service';

@Component({
  selector: 'app-admin-audit',
  standalone: true,
  imports: [CommonModule, DatePipe],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Traçabilité</p>
          <h1 class="page-title">Journal d'audit</h1>
          <p class="text-slate-600 text-sm mt-1.5 max-w-2xl leading-relaxed">
            Chaque écriture métier est tracée : acteur, action, entité, horodatage.
            Le journal est en ajout seul — aucune modification ni suppression n'est possible.
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error">{{ error() }}</div>
      }

      <div class="card flex flex-wrap items-end gap-3 p-5">
        <div>
          <label class="label">Action</label>
          <select [value]="actionFilter()" (change)="onFilter($any($event.target).value)" class="select w-56">
            <option value="">Toutes les actions</option>
            @for (action of actions(); track action) {
              <option [value]="action">{{ action }}</option>
            }
          </select>
        </div>
        <div class="ml-auto text-sm text-ink-500">
          <span class="badge-slate">{{ total() }} entrée(s)</span>
        </div>
      </div>

      <div class="table-wrap" data-testid="audit-table">
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Horodatage</th>
                <th>Action</th>
                <th>Entité</th>
                <th>Charge utile</th>
              </tr>
            </thead>
            <tbody>
              @for (entry of entries(); track entry.id) {
                <tr class="align-top">
                  <td class="whitespace-nowrap text-ink-500">{{ entry.created_at | date:'short' }}</td>
                  <td><span class="badge-blue">{{ entry.action }}</span></td>
                  <td class="text-ink-600">{{ entry.entity }}</td>
                  <td class="max-w-md">
                    <code class="block truncate rounded-md bg-ink-50 px-2 py-1 font-mono text-xs text-ink-500" [title]="payload(entry)">{{ payload(entry) }}</code>
                  </td>
                </tr>
              } @empty {
                <tr>
                  <td colspan="4">
                    <div class="empty-state border-0">
                      <div class="empty-icon">
                        <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /></svg>
                      </div>
                      <p class="text-sm font-semibold text-ink-700">Aucune entrée</p>
                      <p class="text-sm text-ink-500">Les actions apparaîtront ici dès qu'elles seront exécutées.</p>
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
        <div class="flex items-center justify-between border-t border-ink-100 px-5 py-3">
          <span class="text-xs text-ink-400">{{ entries().length }} / {{ total() }} affichée(s)</span>
          <button (click)="loadMore()" [disabled]="entries().length >= total()" class="btn-secondary btn-sm">
            Charger plus
          </button>
        </div>
      </div>
    </div>
  `,
})
export class AdminAuditComponent implements OnInit {
  private auditService = inject(AuditService);

  readonly entries = signal<AuditEntry[]>([]);
  readonly actions = signal<string[]>([]);
  readonly actionFilter = signal('');
  readonly total = signal(0);
  readonly error = signal('');

  ngOnInit(): void {
    this.auditService.listActions().subscribe({
      next: (body) => this.actions.set(body.actions),
    });
    this.load();
  }

  load(limit = 50): void {
    this.auditService.list({ action: this.actionFilter() || undefined, limit }).subscribe({
      next: (body) => {
        this.entries.set(body.items);
        this.total.set(body.total);
      },
      error: () => this.error.set("Impossible de charger le journal d'audit."),
    });
  }

  onFilter(action: string): void {
    this.actionFilter.set(action);
    this.load();
  }

  loadMore(): void {
    this.load(this.entries().length + 50);
  }

  payload(entry: AuditEntry): string {
    return JSON.stringify(entry.payload);
  }
}
