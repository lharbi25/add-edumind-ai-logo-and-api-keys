import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { AdminAuditComponent } from './admin-audit.component';
import { environment } from '../../../environments/environment';

describe('AdminAuditComponent', () => {
  let component: AdminAuditComponent;
  let fixture: ComponentFixture<AdminAuditComponent>;
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AdminAuditComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(AdminAuditComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load audit actions + entries', () => {
    fixture.detectChanges();

    http
      .expectOne(`${environment.apiUrl}/audit/actions`)
      .flush({ actions: ['SEED_LOAD', 'LLM_CALL', 'PLAN_CREATED'] });

    const req = http.expectOne(
      (r) => r.url === `${environment.apiUrl}/audit` && r.params.get('limit') === '50'
    );
    expect(req.request.method).toBe('GET');
    req.flush({
      total: 1,
      items: [
        {
          id: 'a1',
          actor_id: null,
          action: 'SEED_LOAD',
          entity: 'database',
          entity_id: null,
          payload: { users: 132, rooms: 12 },
          created_at: '2026-12-10T10:00:00Z',
        },
      ],
    });

    expect(component.actions().length).toBe(3);
    expect(component.entries()[0].action).toBe('SEED_LOAD');
    expect(component.total()).toBe(1);
  });

  it('should filter by action', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/audit/actions`).flush({ actions: ['LLM_CALL'] });
    http
      .expectOne((r) => r.url === `${environment.apiUrl}/audit`)
      .flush({ total: 0, items: [] });

    component.onFilter('LLM_CALL');

    const req = http.expectOne(
      (r) =>
        r.url === `${environment.apiUrl}/audit` &&
        r.params.get('action') === 'LLM_CALL' &&
        r.params.get('limit') === '50'
    );
    expect(req.request.method).toBe('GET');
    req.flush({ total: 0, items: [] });
  });

  it('should render the append-only notice', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/audit/actions`).flush({ actions: [] });
    http
      .expectOne((r) => r.url === `${environment.apiUrl}/audit`)
      .flush({ total: 0, items: [] });

    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('h1')?.textContent).toContain("Journal d'audit");
    expect(el.textContent).toContain('ajout seul');
  });
});
