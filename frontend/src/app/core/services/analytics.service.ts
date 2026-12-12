/* Frontend service for supervisor analytics. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  CourseAnalytics,
  CourseComparisonRow,
  InstitutionOverview,
  StudentTrend,
  SupportStudent,
} from '../models/analytics.model';

@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/analytics`;

  overview(): Observable<InstitutionOverview> {
    return this.http.get<InstitutionOverview>(`${this.apiUrl}/overview`);
  }

  course(courseId: string): Observable<CourseAnalytics> {
    return this.http.get<CourseAnalytics>(
      `${this.apiUrl}/courses/${courseId}`
    );
  }

  courseComparison(): Observable<{ courses: CourseComparisonRow[] }> {
    return this.http.get<{ courses: CourseComparisonRow[] }>(
      `${this.apiUrl}/courses`
    );
  }

  studentsNeedingSupport(
    courseId: string
  ): Observable<{ course_id: string; students: SupportStudent[] }> {
    return this.http.get<{ course_id: string; students: SupportStudent[] }>(
      `${this.apiUrl}/courses/${courseId}/students-needing-support`
    );
  }

  studentTrend(userId: string, courseId?: string): Observable<StudentTrend> {
    const params: Record<string, string> = {};
    if (courseId) params['course_id'] = courseId;
    return this.http.get<StudentTrend>(
      `${this.apiUrl}/students/${userId}/trend`,
      { params }
    );
  }
}
