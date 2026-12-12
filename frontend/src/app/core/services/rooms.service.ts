/* Frontend service for room management. */
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { Room } from '../models/room.model';

export interface RoomFilters {
  building?: string;
  camera?: boolean;
  min_capacity?: number;
  features?: string;
  available_from?: string;
  available_until?: string;
}

@Injectable({ providedIn: 'root' })
export class RoomsService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/rooms`;

  listRooms(filters: RoomFilters = {}): Observable<Room[]> {
    let params = new HttpParams();
    if (filters.building) {
      params = params.set('building', filters.building);
    }
    if (filters.camera !== undefined && filters.camera !== null) {
      params = params.set('camera', String(filters.camera));
    }
    if (filters.min_capacity !== undefined && filters.min_capacity !== null) {
      params = params.set('min_capacity', String(filters.min_capacity));
    }
    if (filters.features) {
      params = params.set('features', filters.features);
    }
    if (filters.available_from) {
      params = params.set('available_from', filters.available_from);
    }
    if (filters.available_until) {
      params = params.set('available_until', filters.available_until);
    }
    return this.http.get<Room[]>(this.apiUrl, { params });
  }
}
