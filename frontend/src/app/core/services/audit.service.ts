/* Frontend service for the audit log viewer. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface AuditEntry {
  id: string;
  actor_id: string | null;
  action: string;
  entity: string;
  entity_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

@Injectable({ providedIn: 'root' })
export class AuditService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/audit`;

  list(filters: { action?: string; limit?: number }): Observable<{
    total: number;
    items: AuditEntry[];
  }> {
    const params: Record<string, string> = {};
    if (filters.action) params['action'] = filters.action;
    if (filters.limit) params['limit'] = String(filters.limit);
    return this.http.get<{ total: number; items: AuditEntry[] }>(this.apiUrl, {
      params,
    });
  }

  listActions(): Observable<{ actions: string[] }> {
    return this.http.get<{ actions: string[] }>(`${this.apiUrl}/actions`);
  }
}
