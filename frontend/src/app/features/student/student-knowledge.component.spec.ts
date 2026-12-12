import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { StudentKnowledgeComponent } from './student-knowledge.component';
import { environment } from '../../../environments/environment';
import { Course } from '../../core/models/learning.model';
import { AskResponse, SearchResponse } from '../../core/models/knowledge.model';

describe('StudentKnowledgeComponent', () => {
  let component: StudentKnowledgeComponent;
  let fixture: ComponentFixture<StudentKnowledgeComponent>;
  let http: HttpTestingController;

  const courses: Course[] = [
    { id: 'c1', code: 'DB201', title: 'Bases de données', description: 'SQL', documents: 2 },
    { id: 'c2', code: 'WEB101', title: 'Programmation Web', description: 'HTML', documents: 3 },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StudentKnowledgeComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(StudentKnowledgeComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load the course picker', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    expect(component.courses().length).toBe(2);
    expect(component.selectedCourseId()).toBe('c1');
  });

  it('should run a hybrid search and display scored passages', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);

    component.query.set('clé étrangère');
    component.search();

    const req = http.expectOne(
      (r) =>
        r.url === `${environment.apiUrl}/knowledge/courses/c1/search` &&
        r.params.get('q') === 'clé étrangère'
    );
    expect(req.request.method).toBe('GET');

    const response: SearchResponse = {
      course_id: 'c1',
      query: 'clé étrangère',
      mode: 'hybrid',
      total: 2,
      items: [
        {
          chunk_id: 'k1',
          document_id: 'd1',
          document_title: 'course.pdf',
          page: 1,
          content: 'Une clé étrangère référence la clé primaire.',
          score: 0.042,
          channel: 'text',
        },
        {
          chunk_id: 'k2',
          document_id: 'd1',
          document_title: 'course.pdf',
          page: 2,
          content: 'Transactions ACID.',
          score: 0.031,
          channel: 'vector',
        },
      ],
    };
    req.flush(response);

    expect(component.results()?.total).toBe(2);
    expect(component.results()?.items[0].channel).toBe('text');
    expect(component.searching()).toBe(false);
  });

  it('should ask a grounded question and keep citations', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);

    component.query.set('clé étrangère');
    component.ask();

    const req = http.expectOne(`${environment.apiUrl}/knowledge/courses/c1/ask`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ question: 'clé étrangère' });

    const answer: AskResponse = {
      course_id: 'c1',
      question: 'clé étrangère',
      answer: 'D’après les supports… [1] course.pdf (p. 1) : Une clé étrangère référence…',
      citations: [
        {
          chunk_id: 'k1',
          document_title: 'course.pdf',
          page: 1,
          snippet: 'Une clé étrangère référence la clé primaire.',
          score: 0.042,
        },
      ],
      grounding: { retrieved_chunks: 1, refusal_without_sources: true, extractive: true },
    };
    req.flush(answer);

    expect(component.answer()?.citations.length).toBe(1);
    expect(component.answer()?.grounding.refusal_without_sources).toBe(true);
  });

  it('should show the refusal notice when no sources match', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);

    component.query.set('question sans correspondance');
    component.ask();
    http
      .expectOne(`${environment.apiUrl}/knowledge/courses/c1/ask`)
      .flush(
        { error: { code: 'NO_GROUNDED_SOURCES', message: 'no sources' } },
        { status: 404, statusText: 'Not Found' }
      );

    expect(component.refused()).toBe(true);
    expect(component.answer()).toBeNull();
  });
});
