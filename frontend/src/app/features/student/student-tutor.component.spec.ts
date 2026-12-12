import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { StudentTutorComponent } from './student-tutor.component';
import { environment } from '../../../environments/environment';
import { Course } from '../../core/models/learning.model';
import {
  TutorConversationSummary,
  TutorConversationView,
  TutorTurnResponse,
} from '../../core/models/tutor.model';

describe('StudentTutorComponent', () => {
  let component: StudentTutorComponent;
  let fixture: ComponentFixture<StudentTutorComponent>;
  let http: HttpTestingController;

  const courses: Course[] = [
    { id: 'c1', code: 'DB201', title: 'Bases de données', description: 'SQL', documents: 2 },
  ];

  const conversation: TutorConversationView = {
    id: 'conv1',
    course_id: 'c1',
    assistant_id: null,
    title: 'Tutorat — DB201',
    socratic_state: 'scaffold',
    messages: [
      {
        id: 'm1',
        role: 'tutor',
        content: '## Stratégie pédagogique : SCAFFOLD\nL’étudiant est bloqué. Donnez UN indice…',
        citations: [
          { document_title: 'course.pdf', page: 1, snippet: 'Une clé étrangère…' },
        ],
        state_after: 'scaffold',
        created_at: '2026-12-10T10:00:00Z',
      },
    ],
  };

  const history: TutorConversationSummary[] = [
    {
      id: 'conv1',
      course_id: 'c1',
      assistant_id: null,
      title: 'Tutorat — DB201',
      socratic_state: 'scaffold',
      updated_at: '2026-12-10T11:00:00Z',
      created_at: '2026-12-10T10:00:00Z',
    },
  ];

  /** Expect and flush the course-scoped history GET fired by loadConversations(). */
  const flushHistory = (items: TutorConversationSummary[] = history) => {
    const req = http.expectOne(
      (r) => r.method === 'GET' && r.url === `${environment.apiUrl}/tutor/conversations`
    );
    expect(req.request.params.get('course_id')).toBe('c1');
    req.flush({ total: items.length, items });
    return req;
  };

  const flushHistoryError = () => {
    const req = http.expectOne(
      (r) => r.method === 'GET' && r.url === `${environment.apiUrl}/tutor/conversations`
    );
    req.flush('boom', { status: 500, statusText: 'Server Error' });
    return req;
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StudentTutorComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(StudentTutorComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load the course picker', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    flushHistory();
    expect(component.selectedCourseId()).toBe('c1');
  });

  it('should start a conversation with a grounded opening turn', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    flushHistory();

    component.start();
    const req = http.expectOne(`${environment.apiUrl}/tutor/conversations`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ course_id: 'c1' });
    req.flush(conversation);
    flushHistory(); // the list refreshes so the new session appears

    expect(component.conversation()?.socratic_state).toBe('scaffold');
    expect(component.conversation()?.messages[0].citations.length).toBe(1);
    expect(component.loading()).toBe(false);
  });

  it('should send a message and append the tutor reply + citations', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    flushHistory();
    component.start();
    http.expectOne(`${environment.apiUrl}/tutor/conversations`).flush(conversation);
    flushHistory();

    component.draft.set('La clé étrangère référence la clé primaire');
    component.send();
    const req = http.expectOne(
      `${environment.apiUrl}/tutor/conversations/conv1/messages`
    );
    expect(req.request.body).toEqual({ text: 'La clé étrangère référence la clé primaire' });

    const turn: TutorTurnResponse = {
      quality: 'partial',
      socratic_state: 'clarify',
      reply: '## Stratégie pédagogique : CLARIFY\nQuestion plus précise…',
      citations: [{ document_title: 'course.pdf', page: 1, snippet: '…' }],
    };
    req.flush(turn);
    flushHistory(); // the list refreshes (updated_at changed)

    const messages = component.conversation()?.messages ?? [];
    expect(messages.length).toBe(3); // opening + student + tutor reply
    expect(messages[1].role).toBe('student');
    expect(messages[2].content).toContain('CLARIFY');
    expect(component.conversation()?.socratic_state).toBe('clarify');
    expect(component.draft()).toBe('');
  });

  it('should load the FSRS review plan with urgency', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    flushHistory();

    component.loadReviewPlan();
    const req = http.expectOne(`${environment.apiUrl}/tutor/courses/c1/review-plan`);
    req.flush({
      course_id: 'c1',
      concepts: [
        { concept: 'SQL', score: 20, fsrs_rating: 1, stability_days: 0.4, due: '2026-12-11T10:00:00Z' },
      ],
      urgency: {
        forgetting_cost: 0.0,
        urgency: 'low',
        due_count: 1,
        total_cards: 1,
        recommendation: 'Quelques notions à revoir.',
      },
    });

    expect(component.reviewPlan()?.concepts[0].fsrs_rating).toBe(1);
    expect(component.reviewPlan()?.urgency.recommendation).toContain('revoir');
  });

  it('should generate a personalized exercise', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    flushHistory();

    component.generateExercise();
    const req = http.expectOne(`${environment.apiUrl}/tutor/courses/c1/exercise`);
    expect(req.request.method).toBe('POST');
    req.flush({
      exercise: 'Explique avec tes mots…',
      target_concept: 'SQL',
      grounded: true,
      citation: { document_title: 'course.pdf', page: 1, snippet: '…' },
      student_mastery: 0.2,
    });

    expect(component.exercise()?.target_concept).toBe('SQL');
    expect(component.exercise()?.grounded).toBe(true);
  });

  describe('conversation history (resume)', () => {
    it('should expose previous conversations for the selected course', () => {
      fixture.detectChanges();
      http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
      flushHistory();

      expect(component.conversations().length).toBe(1);
      expect(component.conversations()[0].title).toBe('Tutorat — DB201');
      expect(component.conversationsLoading()).toBe(false);
      expect(component.conversationsError()).toBe('');
    });

    it('should keep the empty state when the student has no past session', () => {
      fixture.detectChanges();
      http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
      flushHistory([]);

      expect(component.conversations().length).toBe(0);
      expect(component.conversationsError()).toBe('');
    });

    it('should surface a non-blocking error when the history cannot load', () => {
      fixture.detectChanges();
      http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
      flushHistoryError();

      expect(component.conversationsLoading()).toBe(false);
      expect(component.conversationsError()).toContain('Impossible de charger');
    });

    it('should resume a past conversation and continue the same conversation', () => {
      fixture.detectChanges();
      http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
      flushHistory();

      component.resume('conv1');
      const req = http.expectOne(`${environment.apiUrl}/tutor/conversations/conv1`);
      expect(req.request.method).toBe('GET');
      req.flush(conversation);

      // Loaded history messages are rendered in the conversation view.
      expect(component.resumingId()).toBe('');
      expect(component.conversation()?.id).toBe('conv1');
      expect(component.conversation()?.messages.length).toBe(1);

      // Continuing posts into the SAME conversation — no second engine.
      component.draft.set('Voici ma réponse reprise');
      component.send();
      const send = http.expectOne(
        `${environment.apiUrl}/tutor/conversations/conv1/messages`
      );
      send.flush({
        quality: 'correct',
        socratic_state: 'confirm',
        reply: '## Stratégie pédagogique : CONFIRM\nExact…',
        citations: [],
      });
      flushHistory();

      expect(component.conversation()?.messages.length).toBe(3);
      expect(component.conversation()?.socratic_state).toBe('confirm');
    });

    it('should keep the course selector consistent with the resumed conversation', () => {
      fixture.detectChanges();
      http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
      flushHistory([]);

      const otherCourse = { ...conversation, course_id: 'c2' };
      component.resume('conv1');
      http.expectOne(`${environment.apiUrl}/tutor/conversations/conv1`).flush(otherCourse);
      expect(component.selectedCourseId()).toBe('c2');
    });
  });
});
