/* Frontend service for the student learning loop. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AttemptSummary,
  Course,
  CourseSummary,
  LearningProgress,
  MockAttempt,
  MockExam,
} from '../models/learning.model';

@Injectable({ providedIn: 'root' })
export class LearningService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/learning`;

  listCourses(): Observable<Course[]> {
    return this.http.get<Course[]>(`${this.apiUrl}/courses`);
  }

  summarize(courseCode: string): Observable<CourseSummary> {
    return this.http.post<CourseSummary>(`${this.apiUrl}/summarize`, {
      course_code: courseCode,
    });
  }

  generateMockExam(
    courseCode: string,
    questionCount = 10
  ): Observable<MockExam> {
    return this.http.post<MockExam>(`${this.apiUrl}/mock-exams`, {
      course_code: courseCode,
      question_count: questionCount,
    });
  }

  grade(mockExamId: string, answers: Record<string, unknown>): Observable<MockAttempt> {
    return this.http.post<MockAttempt>(
      `${this.apiUrl}/mock-exams/${mockExamId}/grade`,
      { answers }
    );
  }

  listMyAttempts(): Observable<{ total: number; items: AttemptSummary[] }> {
    return this.http.get<{ total: number; items: AttemptSummary[] }>(
      `${this.apiUrl}/attempts`
    );
  }

  progress(): Observable<LearningProgress> {
    return this.http.get<LearningProgress>(`${this.apiUrl}/progress`);
  }
}
