import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { TeacherAssistantsComponent } from './teacher-assistants.component';
import { environment } from '../../../environments/environment';
import { Course } from '../../core/models/learning.model';
import { TeacherAssistantView } from '../../core/models/tutor.model';

describe('TeacherAssistantsComponent', () => {
  let component: TeacherAssistantsComponent;
  let fixture: ComponentFixture<TeacherAssistantsComponent>;
  let http: HttpTestingController;

  const courses: Course[] = [
    { id: 'c1', code: 'DB201', title: 'Bases de données', description: 'SQL', documents: 2 },
  ];

  const assistants: TeacherAssistantView[] = [
    {
      id: 'a1',
      course_id: 'c1',
      course_code: 'DB201',
      created_by: 'u1',
      name: 'Tuteur SQL',
      description: null,
      difficulty_level: 'advanced',
      teaching_instructions: 'Toujours donner un exemple.',
      allowed_capabilities: ['explain', 'socratic'],
      socratic_mode: true,
      active: true,
      created_at: '2026-12-10T10:00:00Z',
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [TeacherAssistantsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(TeacherAssistantsComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and list existing assistants', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/tutor/assistants`).flush({ total: 1, items: assistants });

    expect(component.assistants().length).toBe(1);
    expect(component.assistants()[0].name).toBe('Tuteur SQL');
    expect(component.formCourseId()).toBe('c1');
  });

  it('should create an assistant with the selected capabilities', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/tutor/assistants`).flush({ total: 0, items: [] });

    component.formName.set('Tuteur avancé');
    component.formLevel.set('advanced');
    component.toggleCapability('exercise'); // add 'exercise'
    component.create();

    const req = http.expectOne(
      (r) => r.url === `${environment.apiUrl}/tutor/assistants`
    );
    expect(req.request.method).toBe('POST');
    expect(req.request.body.allowed_capabilities).toContain('exercise');
    expect(req.request.body.difficulty_level).toBe('advanced');
    req.flush({ ...assistants[0], name: 'Tuteur avancé', allowed_capabilities: ['explain', 'socratic', 'exercise'] });
    http.expectOne(`${environment.apiUrl}/tutor/assistants`).flush({ total: 1, items: assistants });

    expect(component.creating()).toBe(false);
    expect(component.formName()).toBe('');
  });

  it('should surface a duplicate-name error', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/tutor/assistants`).flush({ total: 0, items: [] });

    component.formName.set('Existant');
    component.create();
    http
      .expectOne(`${environment.apiUrl}/tutor/assistants`)
      .flush(
        { error: { code: 'ASSISTANT_EXISTS', message: 'exists' } },
        { status: 400, statusText: 'Bad Request' }
      );

    expect(component.error()).toContain('porte déjà ce nom');
  });

  it('should toggle an assistant active state', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http.expectOne(`${environment.apiUrl}/tutor/assistants`).flush({ total: 1, items: assistants });

    component.toggleActive(assistants[0]);
    const req = http.expectOne(
      `${environment.apiUrl}/tutor/assistants/a1`
    );
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ active: false });
    req.flush({ ...assistants[0], active: false });
    http.expectOne(`${environment.apiUrl}/tutor/assistants`).flush({ total: 1, items: assistants });
  });
});
