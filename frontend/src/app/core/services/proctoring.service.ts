/* Frontend service for the proctoring review console. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ProctoringIncident,
  ProctoringSession,
  SessionReport,
} from '../models/proctoring.model';

export interface IncidentReviewRequest {
  decision: 'confirmed' | 'dismissed';
  comment: string;
}

@Injectable({ providedIn: 'root' })
export class ProctoringService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/proctoring`;

  listIncidents(filters: {
    status?: string;
    exam_id?: string;
  }): Observable<{ total: number; items: ProctoringIncident[] }> {
    const params: Record<string, string> = {};
    if (filters.status) params['status'] = filters.status;
    if (filters.exam_id) params['exam_id'] = filters.exam_id;
    return this.http.get<{ total: number; items: ProctoringIncident[] }>(
      `${this.apiUrl}/incidents`,
      { params }
    );
  }

  getIncident(id: string): Observable<ProctoringIncident> {
    return this.http.get<ProctoringIncident>(`${this.apiUrl}/incidents/${id}`);
  }

  review(
    id: string,
    review: IncidentReviewRequest
  ): Observable<ProctoringIncident> {
    return this.http.patch<ProctoringIncident>(
      `${this.apiUrl}/incidents/${id}`,
      review
    );
  }

  listSessions(examId?: string): Observable<ProctoringSession[]> {
    const params: Record<string, string> = {};
    if (examId) params['exam_id'] = examId;
    return this.http.get<ProctoringSession[]>(`${this.apiUrl}/sessions`, {
      params,
    });
  }

  sessionReport(examId: string): Observable<SessionReport> {
    return this.http.get<SessionReport>(`${this.apiUrl}/reports/${examId}`);
  }
}
