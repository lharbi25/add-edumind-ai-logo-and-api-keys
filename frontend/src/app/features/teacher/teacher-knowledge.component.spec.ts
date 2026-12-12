import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { TeacherKnowledgeComponent } from './teacher-knowledge.component';
import { environment } from '../../../environments/environment';
import { Course } from '../../core/models/learning.model';
import { KnowledgeDocument } from '../../core/models/knowledge.model';

describe('TeacherKnowledgeComponent', () => {
  let component: TeacherKnowledgeComponent;
  let fixture: ComponentFixture<TeacherKnowledgeComponent>;
  let http: HttpTestingController;

  const courses: Course[] = [
    { id: 'c1', code: 'DB201', title: 'Bases de données', description: 'SQL', documents: 2 },
  ];

  const documents: KnowledgeDocument[] = [
    {
      id: 'd1',
      course_id: 'c1',
      title: 'course.pdf',
      file_type: 'pdf',
      file_size_bytes: 2048,
      status: 'ready',
      chunk_count: 5,
      checksum_sha256: 'abc',
      created_at: '2026-12-10T10:00:00Z',
      job: { status: 'completed', attempts: 1, progress: 1, error_message: null },
    },
    {
      id: 'd2',
      course_id: 'c1',
      title: 'broken.pdf',
      file_type: 'pdf',
      file_size_bytes: 4096,
      status: 'failed',
      chunk_count: 0,
      checksum_sha256: 'def',
      created_at: '2026-12-10T10:05:00Z',
      job: { status: 'failed', attempts: 1, progress: 0.4, error_message: 'No text' },
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [TeacherKnowledgeComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(TeacherKnowledgeComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create, load courses then documents', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http
      .expectOne(`${environment.apiUrl}/knowledge/courses/c1/documents`)
      .flush({ total: 2, items: documents });

    expect(component.selectedCourseId()).toBe('c1');
    expect(component.documents().length).toBe(2);
    const ready = component.documents()[0];
    expect(ready.status).toBe('ready');
    expect(ready.job?.status).toBe('completed');
  });

  it('should retry a failed ingestion', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http
      .expectOne(`${environment.apiUrl}/knowledge/courses/c1/documents`)
      .flush({ total: 2, items: documents });

    component.reingest(documents[1]);
    const req = http.expectOne(
      `${environment.apiUrl}/knowledge/courses/c1/documents/d2/reingest`
    );
    expect(req.request.method).toBe('POST');
    req.flush({ ...documents[1], status: 'ready', chunk_count: 3 });
    http
      .expectOne(`${environment.apiUrl}/knowledge/courses/c1/documents`)
      .flush({ total: 2, items: [{ ...documents[1], status: 'ready', chunk_count: 3 }] });

    expect(component.documents()[0].status).toBe('ready');
  });

  it('should surface a type-not-allowed upload error', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/learning/courses`).flush(courses);
    http
      .expectOne(`${environment.apiUrl}/knowledge/courses/c1/documents`)
      .flush({ total: 0, items: [] });

    const file = new File(['MZ'], 'virus.exe', { type: 'application/octet-stream' });
    component.selectedFile.set(file);
    component.upload();

    const req = http.expectOne(
      (r) => r.url === `${environment.apiUrl}/knowledge/courses/c1/documents`
    );
    expect(req.request.method).toBe('POST');
    req.flush(
      { error: { code: 'FILE_TYPE_NOT_ALLOWED', message: 'not allowed' } },
      { status: 400, statusText: 'Bad Request' }
    );

    expect(component.error()).toContain('non autorisé');
    expect(component.uploading()).toBe(false);
  });
});
