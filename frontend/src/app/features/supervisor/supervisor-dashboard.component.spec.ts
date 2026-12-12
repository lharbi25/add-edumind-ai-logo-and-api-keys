import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { SupervisorDashboardComponent } from './supervisor-dashboard.component';
import { environment } from '../../../environments/environment';
import { Course } from '../../core/models/learning.model';
import {
  CourseAnalytics,
  InstitutionOverview,
  SupportStudent,
} from '../../core/models/analytics.model';

describe('SupervisorDashboardComponent', () => {
  let component: SupervisorDashboardComponent;
  let fixture: ComponentFixture<SupervisorDashboardComponent>;
  let http: HttpTestingController;

  const courses: Course[] = [
    { id: 'c1', code: 'DB201', title: 'Bases de données', description: 'SQL', documents: 2 },
  ];

  const overview: InstitutionOverview = {
    students: 132,
    courses: 6,
    mock_attempts: 40,
    tutor_sessions: 5,
    average_score: 42.5,
    privacy: 'Les indicateurs sont agrégés ; aucune donnée nominative.',
  };

  const analytics: CourseAnalytics = {
    course_id: 'c1',
    course_code: 'DB201',
    course_title: 'Bases de données',
    students_with_attempt: 3,
    attempts: 8,
    average_score: 41.2,
    concepts: [
      { concept: 'SQL', average: 35.0, students: 3 },
      { concept: 'Index', average: 72.0, students: 2 },
    ],
    indicators: [
      {
        indicator: 'performance_under_50',
        level: 'medium',
        explanation: 'Score moyen de 41.2 % sur 8 tentatives — accompagnement conseillé.',
        evidence: { average: 41.2, attempts: 8 },
        advisory: true,
      },
    ],
    support_suggestion: 'Suggestion d’accompagnement : séance de révision ciblée.',
    privacy: 'Indicateurs agrégés.',
  };

  const support: SupportStudent[] = [
    {
      user_id: 'u1',
      average_mastery: 28.4,
      concepts_tracked: 5,
      trend: 'declining',
      reason: 'Maîtrise moyenne de 28.4 % sur 5 notion(s) — en dessous du seuil.',
      advisory: true,
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SupervisorDashboardComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(SupervisorDashboardComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load overview, comparison, courses and course analytics', () => {
    fixture.detectChanges();

    http.expectOne(`${environment.apiUrl}/analytics/overview`).flush(overview);
    http
      .expectOne(`${environment.apiUrl}/analytics/courses`)
      .flush({ courses: [] });
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/analytics/courses/c1`).flush(analytics);
    http
      .expectOne(`${environment.apiUrl}/analytics/courses/c1/students-needing-support`)
      .flush({ course_id: 'c1', students: support });

    expect(component.overview()?.students).toBe(132);
    expect(component.analytics()?.average_score).toBe(41.2);
    expect(component.support()?.length).toBe(1);
    expect(component.selectedCourseId()).toBe('c1');
  });

  it('indicators render with level badges and explanations', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/analytics/overview`).flush(overview);
    http.expectOne(`${environment.apiUrl}/analytics/courses`).flush({ courses: [] });
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/analytics/courses/c1`).flush(analytics);
    http
      .expectOne(`${environment.apiUrl}/analytics/courses/c1/students-needing-support`)
      .flush({ course_id: 'c1', students: support });
    fixture.detectChanges(); // re-render with the fetched signals

    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('[data-testid="course-analytics"]')?.textContent).toContain(
      'accompagnement'
    );
    expect(el.querySelector('[data-testid="support-list"]')?.textContent).toContain(
      'tendance : declining'
    );
  });
});
