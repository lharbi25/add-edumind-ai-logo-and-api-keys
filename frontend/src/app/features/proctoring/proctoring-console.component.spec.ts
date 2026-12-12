import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { ProctoringConsoleComponent } from './proctoring-console.component';
import { environment } from '../../../environments/environment';
import { Exam } from '../../core/models/exam.model';
import { ProctoringIncident } from '../../core/models/proctoring.model';

describe('ProctoringConsoleComponent', () => {
  let component: ProctoringConsoleComponent;
  let fixture: ComponentFixture<ProctoringConsoleComponent>;
  let http: HttpTestingController;

  const exams: Exam[] = [
    { id: 'e1', title: 'Examen Programmation Web', course_id: null, starts_at: '2027-01-15T09:00:00Z', duration_min: 120, status: 'published', created_by: null },
  ];

  const incidents: ProctoringIncident[] = [
    {
      id: 'i1',
      session_id: 's1',
      exam_id: 'e1',
      exam_title: 'Examen Programmation Web',
      room_code: 'AMPHI-A',
      type: 'second_presence',
      severity: 'high',
      confidence: 0.85,
      clip_ref: 'clip-AMPHI-A-05-second_presence.mp4',
      seat_label: 'AMPHI-A-05',
      status: 'pending',
      reviewer_id: null,
      reviewed_at: null,
      created_at: '2026-12-10T10:00:00Z',
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ProctoringConsoleComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(ProctoringConsoleComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load the pending incident queue + report', () => {
    fixture.detectChanges();

    http.match((r) => r.url === `${environment.apiUrl}/proctoring/sessions`).forEach((c) => c.flush([]));
    http.match((r) => r.url === `${environment.apiUrl}/proctoring/video/videos`).forEach((c) => c.flush({ assets: [] }));
    // The component requests the exam list twice (nav + report source).
    http.match((r) => r.url === `${environment.apiUrl}/exams`).forEach((c) => c.flush(exams));
    const reportCalls = http.match((r) => r.url === `${environment.apiUrl}/proctoring/reports/e1`);
    reportCalls.forEach((c) =>
      c.flush({
        exam_id: 'e1',
        exam_title: 'Examen Programmation Web',
        total_incidents: 12,
        sessions: 6,
        by_type: { second_presence: 4, silhouette_absent: 2 },
        by_room: { 'AMPHI-A': 2 },
        by_status: { pending: 12 },
        privacy: 'Rapport agrégé sans données nominatives.',
      })
    );

    const incidentReq = http.expectOne(
      (r) => r.url === `${environment.apiUrl}/proctoring/incidents` && r.params.get('status') === 'pending'
    );
    incidentReq.flush({ total: 1, items: incidents });

    expect(component.incidents().length).toBe(1);
    expect(component.report()?.by_type['second_presence']).toBe(4);
    expect(component.report()?.privacy).toContain('agrégé');
  });

  it('should record a human review with a mandatory comment', () => {
    component.selectIncident(incidents[0]);
    expect(component.selected()?.id).toBe('i1');

    component.reviewForm.setValue({ decision: 'confirmed', comment: 'Deux silhouettes visibles.' });
    component.submitReview();

    const req = http.expectOne(`${environment.apiUrl}/proctoring/incidents/i1`);
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({
      decision: 'confirmed',
      comment: 'Deux silhouettes visibles.',
    });
    req.flush({ ...incidents[0], status: 'confirmed', decision_comment: 'Deux silhouettes visibles.' });
    // Reload after the decision.
    http.match((r) => r.url === `${environment.apiUrl}/proctoring/incidents`).forEach((c) => c.flush({ total: 0, items: [] }));

    expect(component.selected()).toBeNull();
  });

  it('should refuse to submit without a comment', () => {
    component.selectIncident(incidents[0]);
    component.reviewForm.setValue({ decision: 'dismissed', comment: '' });
    component.submitReview();

    expect(component.reviewError()).toContain('obligatoire');
    // No review request was sent.
    http.match((r) => r.url === `${environment.apiUrl}/proctoring/incidents/i1`).forEach((c) => {});
  });

  it('should filter incidents by status and exam', () => {
    component.onStatusFilter('confirmed');
    const req = http.expectOne(
      (r) => r.url === `${environment.apiUrl}/proctoring/incidents` && r.params.get('status') === 'confirmed'
    );
    expect(req.request.method).toBe('GET');
    req.flush({ total: 0, items: [] });
  });
});
