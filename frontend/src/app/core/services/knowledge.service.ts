/* Frontend service for the Academic Knowledge Engine. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AskResponse,
  KnowledgeDocument,
  ProcessingJobView,
  SearchResponse,
} from '../models/knowledge.model';

@Injectable({ providedIn: 'root' })
export class KnowledgeService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/knowledge`;

  listDocuments(courseId: string): Observable<{ total: number; items: KnowledgeDocument[] }> {
    return this.http.get<{ total: number; items: KnowledgeDocument[] }>(
      `${this.apiUrl}/courses/${courseId}/documents`
    );
  }

  uploadDocument(
    courseId: string,
    file: File
  ): Observable<KnowledgeDocument> {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<KnowledgeDocument>(
      `${this.apiUrl}/courses/${courseId}/documents`,
      form
    );
  }

  reingest(courseId: string, documentId: string): Observable<KnowledgeDocument> {
    return this.http.post<KnowledgeDocument>(
      `${this.apiUrl}/courses/${courseId}/documents/${documentId}/reingest`,
      {}
    );
  }

  search(
    courseId: string,
    query: string,
    topK = 5
  ): Observable<SearchResponse> {
    return this.http.get<SearchResponse>(
      `${this.apiUrl}/courses/${courseId}/search`,
      { params: { q: query, top_k: String(topK) } }
    );
  }

  ask(courseId: string, question: string): Observable<AskResponse> {
    return this.http.post<AskResponse>(
      `${this.apiUrl}/courses/${courseId}/ask`,
      { question }
    );
  }

  listJobs(filters: { job_type?: string; status?: string }): Observable<{
    total: number;
    items: ProcessingJobView[];
  }> {
    const params: Record<string, string> = {};
    if (filters.job_type) params['job_type'] = filters.job_type;
    if (filters.status) params['status'] = filters.status;
    return this.http.get<{ total: number; items: ProcessingJobView[] }>(
      `${this.apiUrl}/jobs`,
      { params }
    );
  }
}
