/* Frontend service for the Personal AI Tutor. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ExerciseResponse,
  ReviewPlan,
  TeacherAssistantView,
  TutorConversationSummary,
  TutorConversationView,
  TutorTurnResponse,
} from '../models/tutor.model';

export interface AssistantCreateRequest {
  course_id: string;
  name: string;
  description?: string;
  difficulty_level: 'beginner' | 'intermediate' | 'advanced';
  teaching_instructions?: string;
  allowed_capabilities: string[];
  socratic_mode: boolean;
}

@Injectable({ providedIn: 'root' })
export class TutorService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/tutor`;

  listConversations(
    courseId?: string
  ): Observable<{ total: number; items: TutorConversationSummary[] }> {
    const params: Record<string, string> = {};
    if (courseId) params['course_id'] = courseId;
    return this.http.get<{ total: number; items: TutorConversationSummary[] }>(
      `${this.apiUrl}/conversations`,
      { params }
    );
  }

  startConversation(
    courseId: string,
    assistantId?: string
  ): Observable<TutorConversationView> {
    return this.http.post<TutorConversationView>(`${this.apiUrl}/conversations`, {
      course_id: courseId,
      ...(assistantId ? { assistant_id: assistantId } : {}),
    });
  }

  getConversation(id: string): Observable<TutorConversationView> {
    return this.http.get<TutorConversationView>(`${this.apiUrl}/conversations/${id}`);
  }

  sendMessage(id: string, text: string): Observable<TutorTurnResponse> {
    return this.http.post<TutorTurnResponse>(
      `${this.apiUrl}/conversations/${id}/messages`,
      { text }
    );
  }

  reviewPlan(courseId: string): Observable<ReviewPlan> {
    return this.http.get<ReviewPlan>(`${this.apiUrl}/courses/${courseId}/review-plan`);
  }

  exercise(courseId: string): Observable<ExerciseResponse> {
    return this.http.post<ExerciseResponse>(
      `${this.apiUrl}/courses/${courseId}/exercise`,
      {}
    );
  }

  listAssistants(
    courseId?: string
  ): Observable<{ total: number; items: TeacherAssistantView[] }> {
    const params: Record<string, string> = {};
    if (courseId) params['course_id'] = courseId;
    return this.http.get<{ total: number; items: TeacherAssistantView[] }>(
      `${this.apiUrl}/assistants`,
      { params }
    );
  }

  createAssistant(
    payload: AssistantCreateRequest
  ): Observable<TeacherAssistantView> {
    return this.http.post<TeacherAssistantView>(`${this.apiUrl}/assistants`, payload);
  }

  updateAssistant(
    id: string,
    fields: Partial<AssistantCreateRequest> & { active?: boolean }
  ): Observable<TeacherAssistantView> {
    return this.http.patch<TeacherAssistantView>(
      `${this.apiUrl}/assistants/${id}`,
      fields
    );
  }
}
