import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { AdminUsersComponent } from './admin-users.component';
import { environment } from '../../../environments/environment';
import { AuthService } from '../../core/services/auth.service';

describe('AdminUsersComponent', () => {
  let component: AdminUsersComponent;
  let fixture: ComponentFixture<AdminUsersComponent>;
  let http: HttpTestingController;

  const users = [
    {
      id: 'u1',
      email: 'admin@edumind.demo',
      full_name: 'Admin Demo',
      role: 'admin' as const,
      group_label: null,
      created_at: '2026-01-01T09:00:00Z',
      archived_at: null,
    },
    {
      id: 'u2',
      email: 'teacher@edumind.demo',
      full_name: 'Teacher Demo',
      role: 'teacher' as const,
      group_label: null,
      created_at: '2026-01-02T09:00:00Z',
      archived_at: null,
    },
    {
      id: 'u3',
      email: 'old@edumind.demo',
      full_name: 'Old Account',
      role: 'student' as const,
      group_label: 'G1',
      created_at: '2026-01-03T09:00:00Z',
      archived_at: '2026-06-01T09:00:00Z',
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AdminUsersComponent],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: AuthService,
          useValue: { user: () => ({ id: 'u1', role: 'admin' }) },
        },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(AdminUsersComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should load users and hide archived ones by default', () => {
    fixture.detectChanges();

    const req = http.expectOne(`${environment.apiUrl}/users`);
    expect(req.request.params.get('include_archived')).toBeNull();
    req.flush(users);

    expect(component.users().length).toBe(3);
    // The archived account is filtered out client-side by default.
    expect(component.filtered().length).toBe(2);
  });

  it('should filter by search text and role', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/users`).flush(users);

    component.search.set('teacher');
    expect(component.filtered().length).toBe(1);
    expect(component.filtered()[0].email).toBe('teacher@edumind.demo');

    component.search.set('');
    component.roleFilter.set('admin');
    expect(component.filtered().length).toBe(1);
    expect(component.filtered()[0].role).toBe('admin');
  });

  it('should show archived accounts only when toggled', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/users`).flush(users);

    component.showArchived.set(true);
    expect(component.filtered().length).toBe(3);

    component.showArchived.set(false);
    expect(component.filtered().length).toBe(2);
  });

  it('should create a user and surface a notice', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/users`).flush(users);

    component.createForm.patchValue({
      full_name: 'Nadia Lefèvre',
      email: 'n.lefevre@edumind-demo.net',
      password: 'strong-password-48',
      role: 'teacher',
    });
    component.createUser();

    const req = http.expectOne(`${environment.apiUrl}/users`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body.email).toBe('n.lefevre@edumind-demo.net');
    req.flush({ ...users[1], id: 'u4', email: 'n.lefevre@edumind-demo.net' });
    // The list reload follows the creation.
    const reload = http.expectOne(`${environment.apiUrl}/users`);
    expect(reload.request.method).toBe('GET');
    reload.flush(users);

    expect(component.notice()).toContain('n.lefevre@edumind-demo.net');
  });

  it('should archive through the API and report failures', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/users`).flush(users);

    component.archive(users[1]);

    const req = http.expectOne(
      `${environment.apiUrl}/users/u2/archive`
    );
    expect(req.request.method).toBe('POST');
    req.flush(
      { error: { code: 'SELF_CHANGE_FORBIDDEN', message: 'interdit' } },
      { status: 400, statusText: 'Bad Request' }
    );

    expect(component.error()).toContain('interdit');
  });
});
