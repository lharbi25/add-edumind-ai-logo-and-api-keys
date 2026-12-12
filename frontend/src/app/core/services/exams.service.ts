/* Frontend service for exam management, allocation, and CSV export. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { Allocation, Exam, ExamRegistration, SeatingPlan } from '../models/exam.model';

export interface ExamCreateRequest {
  title: string;
  course_id?: string | null;
  starts_at: string;
  duration_min: number;
  status?: string;
}

export interface ExamRegistrationRequest {
  user_ids: string[];
}

@Injectable({ providedIn: 'root' })
export class ExamsService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/exams`;

  listExams(): Observable<Exam[]> {
    return this.http.get<Exam[]>(this.apiUrl);
  }

  createExam(payload: ExamCreateRequest): Observable<Exam> {
    return this.http.post<Exam>(this.apiUrl, payload);
  }

  registerStudents(examId: string, payload: ExamRegistrationRequest): Observable<ExamRegistration[]> {
    return this.http.post<ExamRegistration[]>(`${this.apiUrl}/${examId}/registrations`, payload);
  }

  allocate(examId: string): Observable<Allocation[]> {
    return this.http.post<Allocation[]>(`${this.apiUrl}/${examId}/allocations`, {});
  }

  getSeatingPlan(examId: string): Observable<SeatingPlan> {
    return this.http.get<SeatingPlan>(`${this.apiUrl}/${examId}/allocations/seating-plan`);
  }

  downloadAttendanceCsv(examId: string, title: string): void {
    const url = `${this.apiUrl}/${examId}/allocations/attendance.csv`;
    this.http.get(url, { responseType: 'blob' }).subscribe((blob) => {
      const a = document.createElement('a');
      const objectUrl = window.URL.createObjectURL(blob);
      a.href = objectUrl;
      a.download = `attendance_${title.replace(/\s+/g, '_')}_${examId.slice(0, 8)}.csv`;
      a.click();
      window.URL.revokeObjectURL(objectUrl);
    });
  }
}
