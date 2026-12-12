/* Admin room list page with live API filters. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { RoomsService, RoomFilters } from '../../core/services/rooms.service';
import { Room } from '../../core/models/room.model';

@Component({
  selector: 'app-admin-rooms',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Ressources</p>
          <h1 class="page-title">Salles et disponibilité</h1>
          <p class="page-subtitle">Filtrez les salles par bâtiment, capacité et équipements pour préparer vos affectations.</p>
        </div>
      </div>

      <form [formGroup]="filterForm" (ngSubmit)="applyFilters()" class="card grid grid-cols-1 gap-4 p-5 md:grid-cols-4 md:items-end">
        <div>
          <label class="label">Bâtiment</label>
          <input type="text" formControlName="building" class="input" placeholder="Sciences" />
        </div>
        <div>
          <label class="label">Capacité min.</label>
          <input type="number" formControlName="min_capacity" class="input" placeholder="30" />
        </div>
        <div>
          <label class="label">Équipements</label>
          <input type="text" formControlName="features" class="input" placeholder="pc, projector" />
        </div>
        <div>
          <button type="submit" class="btn-primary w-full">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 3c2.755 0 5.455.232 8.083.678.533.09.917.556.917 1.096v1.044a2.25 2.25 0 0 1-.659 1.591l-5.432 5.432a2.25 2.25 0 0 0-.659 1.591v2.927a2.25 2.25 0 0 1-1.244 2.013L9.75 21v-6.568a2.25 2.25 0 0 0-.659-1.591L3.659 7.409A2.25 2.25 0 0 1 3 5.818V4.774c0-.54.384-1.006.917-1.096A48.32 48.32 0 0 1 12 3Z" /></svg>
            Filtrer
          </button>
        </div>
      </form>

      @if (error()) {
        <div class="alert-error">{{ error() }}</div>
      }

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
                  <th>Code</th>
                  <th>Bâtiment</th>
                  <th>Capacité</th>
                  <th>Caméra</th>
                  <th>Équipements</th>
                  <th>Disponible</th>
                </tr>
              </thead>
              <tbody>
                @for (room of rooms(); track room.id) {
                  <tr>
                    <td class="font-semibold text-ink-900">{{ room.code }}</td>
                    <td>{{ room.building }}</td>
                    <td>{{ room.capacity }}</td>
                    <td>
                      @if (room.camera) {
                        <span class="badge-green"><span class="dot"></span>Oui</span>
                      } @else {
                        <span class="badge-slate">Non</span>
                      }
                    </td>
                    <td class="text-ink-500">{{ room.features.join(', ') || '—' }}</td>
                    <td>
                      @if (room.available === true) {
                        <span class="badge-green"><span class="dot"></span>Libre</span>
                      } @else if (room.available === false) {
                        <span class="badge-red"><span class="dot"></span>Occupée</span>
                      } @else {
                        <span class="text-ink-400">—</span>
                      }
                    </td>
                  </tr>
                } @empty {
                  <tr>
                    <td colspan="6">
                      <div class="empty-state border-0">
                        <div class="empty-icon">
                          <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21" /></svg>
                        </div>
                        <p class="text-sm font-semibold text-ink-700">Aucune salle ne correspond aux critères</p>
                        <p class="text-sm text-ink-500">Ajustez vos filtres pour élargir la recherche.</p>
                      </div>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>
    </div>
  `,
})
export class AdminRoomsComponent implements OnInit {
  private fb = inject(FormBuilder);
  private roomsService = inject(RoomsService);

  rooms = signal<Room[]>([]);
  loading = signal(false);
  error = signal<string | null>(null);

  filterForm = this.fb.nonNullable.group({
    building: [''],
    min_capacity: [null as number | null],
    features: [''],
  });

  ngOnInit(): void {
    this.loadRooms();
  }

  applyFilters(): void {
    const raw = this.filterForm.getRawValue();
    const filters: RoomFilters = {
      building: raw.building || undefined,
      min_capacity: raw.min_capacity ?? undefined,
      features: raw.features || undefined,
    };
    this.loadRooms(filters);
  }

  private loadRooms(filters: RoomFilters = {}): void {
    this.loading.set(true);
    this.error.set(null);
    this.roomsService.listRooms(filters).subscribe({
      next: (rooms) => {
        this.rooms.set(rooms);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Impossible de charger les salles.');
        this.loading.set(false);
      },
    });
  }
}
