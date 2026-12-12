import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { StudentDashboardComponent } from './student-dashboard.component';
import { environment } from '../../../environments/environment';
import { AuthService } from '../../core/services/auth.service';
import { Course, LearningProgress, MockAttempt, MockExam } from '../../core/models/learning.model';

describe('StudentDashboardComponent', () => {
  let component: StudentDashboardComponent;
  let fixture: ComponentFixture<StudentDashboardComponent>;
  let http: HttpTestingController;

  const courses: Course[] = [
    { id: 'c1', code: 'DB201', title: 'Bases de données', description: 'SQL', documents: 2 },
    { id: 'c2', code: 'WEB101', title: 'Programmation Web', description: 'HTML', documents: 3 },
  ];

  const emptyProgress: LearningProgress = {
    user_id: 'u1',
    overall_mastery: 0,
    concepts: [],
    weaknesses: [],
    recommendation: 'Commencez par un résumé de cours.',
    attempts: [],
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StudentDashboardComponent],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: AuthService, useValue: { user: () => ({ full_name: 'Student Demo', role: 'student' }) } },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(StudentDashboardComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load courses and progress', () => {
    fixture.detectChanges();

    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/learning/progress`).flush(emptyProgress);
    http.expectOne(`${environment.apiUrl}/learning/attempts`).flush({ total: 0, items: [] });

    expect(component.courses().length).toBe(2);
    expect(component.progress()?.recommendation).toContain('Commencez');
  });

  it('should request a grounded summary from the API', () => {
    component.summarize(courses[0]);

    const req = http.expectOne(`${environment.apiUrl}/learning/summarize`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ course_code: 'DB201' });
    req.flush({
      course_id: 'c1',
      course_code: 'DB201',
      course_title: 'Bases de données',
      key_concepts: ['Modélisation — Entités'],
      qa: [{ question: 'Quel est l’objet ?', answer: 'SQL' }],
      flashcards: [{ front: 'SQL', back: 'Langage de requêtes' }],
      sources: ['Modélisation relationnelle'],
      generation: { provider: 'deterministic', grounded_in_documents: 2, generated_at: '2026-12-10' },
    });

    expect(component.summary()?.sources).toContain('Modélisation relationnelle');
    expect(component.loading()).toBe(false);
  });

  it('should generate a mock exam with the requested count', () => {
    component.generateMock(courses[0]);

    const req = http.expectOne(`${environment.apiUrl}/learning/mock-exams`);
    expect(req.request.body).toEqual({ course_code: 'DB201', question_count: 10 });

    const mock: MockExam = {
      id: 'm1',
      course_id: 'c1',
      title: 'Épreuve blanche — Bases de données',
      blueprint: { mcq: 6, open: 4, total: 10 },
      questions: [
        { id: 'q1', type: 'mcq', text: 'Quelle clause filtre ?', options: ['WHERE', 'HAVING'], weight: 1, concept: 'SQL', source: 'past_exam' },
        { id: 'q2', type: 'open', text: 'Définissez une clé étrangère.', options: null, weight: 2, concept: 'Modélisation', source: 'deterministic_pool' },
      ],
      created_at: '2026-12-10',
    };
    req.flush(mock);

    expect(component.mockExam()?.blueprint.total).toBe(10);
    expect(component.mockExam()?.questions.length).toBe(2);
  });

  it('should collect answers and submit them for deterministic grading', () => {
    component.generateMock(courses[0]);
    http
      .expectOne(`${environment.apiUrl}/learning/mock-exams`)
      .flush({
        id: 'm1',
        course_id: 'c1',
        title: 'Épreuve blanche',
        blueprint: { mcq: 1, open: 1, total: 2 },
        questions: [
          { id: 'q1', type: 'mcq', text: 'Quelle clause ?', options: ['WHERE'], weight: 1, concept: 'SQL', source: 'past_exam' },
        ],
        created_at: '2026-12-10',
      });

    component.setAnswer('q1', 0);
    expect(component.answeredCount()).toBe(1);

    component.submitAnswers();

    const req = http.expectOne(`${environment.apiUrl}/learning/mock-exams/m1/grade`);
    expect(req.request.body).toEqual({ answers: { q1: 0 } });

    const attempt: MockAttempt = {
      id: 'a1',
      mock_exam_id: 'm1',
      user_id: 'u1',
      score: 1,
      max_score: 1,
      feedback: [
        {
          question_id: 'q1',
          type: 'mcq',
          text: 'Quelle clause ?',
          submitted: 0,
          correct: true,
          earned: 1,
          max: 1,
          justification: 'Réponse exacte — correspond à la clé de correction.',
        },
      ],
      weaknesses: [],
      recommendation: 'Aucune faiblesse détectée.',
      created_at: '2026-12-10',
    };
    req.flush(attempt);
    http.expectOne(`${environment.apiUrl}/learning/progress`).flush(emptyProgress);
    http.expectOne(`${environment.apiUrl}/learning/attempts`).flush({ total: 1, items: [] });

    expect(component.attempt()?.score).toBe(1);
    expect(component.attempt()?.feedback[0].justification).toContain('exacte');
    expect(component.mockExam()).toBeNull();
  });

  it('should surface an error when the summary fails', () => {
    component.summarize(courses[0]);
    http
      .expectOne(`${environment.apiUrl}/learning/summarize`)
      .flush({ error: { code: 'COURSE_NOT_FOUND', message: 'not found' } }, { status: 404, statusText: 'Not Found' });

    expect(component.error()).toContain('échoué');
    expect(component.loading()).toBe(false);
  });
});
