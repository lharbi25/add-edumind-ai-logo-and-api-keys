import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { AdminExamsComponent } from './admin-exams.component';
import { environment } from '../../../environments/environment';
import { Exam, SeatingPlan } from '../../core/models/exam.model';

describe('AdminExamsComponent', () => {
  let component: AdminExamsComponent;
  let fixture: ComponentFixture<AdminExamsComponent>;
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AdminExamsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(AdminExamsComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load exams from the API', () => {
    fixture.detectChanges();

    const mockExams: Exam[] = [
      { id: 'exam-1', title: 'Examen de test', course_id: null, starts_at: '2030-01-01T09:00:00Z', duration_min: 60, status: 'draft', created_by: null },
    ];

    const req = http.expectOne(`${environment.apiUrl}/exams`);
    expect(req.request.method).toBe('GET');
    req.flush(mockExams);

    expect(component.exams()).toEqual(mockExams);
  });

  it('should call allocate and load seating plan', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/exams`).flush([]);

    component.allocate('exam-1');

    const allocReq = http.expectOne(`${environment.apiUrl}/exams/exam-1/allocations`);
    expect(allocReq.request.method).toBe('POST');
    allocReq.flush([]);

    const planReq = http.expectOne(`${environment.apiUrl}/exams/exam-1/allocations/seating-plan`);
    expect(planReq.request.method).toBe('GET');

    const plan: SeatingPlan = {
      exam_id: 'exam-1',
      exam_title: 'Examen de test',
      total_students: 1,
      rooms: [
        {
          room_id: 'room-1',
          room_code: 'S101',
          capacity: 30,
          seats: [{ seat_label: 'S101-001', user_id: 'u1', full_name: 'Student', group_label: 'G1' }],
        },
      ],
    };
    planReq.flush(plan);

    expect(component.activeSeatingPlan()).toEqual(plan);
  });
});
