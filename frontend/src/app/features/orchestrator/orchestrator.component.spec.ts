import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { OrchestratorComponent } from './orchestrator.component';
import { environment } from '../../../environments/environment';
import { AgentPlan } from '../../core/models/agent-plan.model';

const PLAN: AgentPlan = {
  plan_id: 'plan-1',
  intent: 'planifier_examen',
  request_text: 'Organise un examen',
  status: 'awaiting_approval',
  steps: [
    {
      id: 1,
      agent: 'orchestrator',
      action: 'classer_intention',
      description: "Classer l'intention",
      status: 'succeeded',
      requires_approval: false,
      depends_on: [],
      duration_ms: 12.5,
      output: { intent: 'planifier_examen' },
    },
    {
      id: 2,
      agent: 'room_agent',
      action: 'select_rooms',
      description: 'Sélectionner les salles',
      status: 'succeeded',
      requires_approval: false,
      depends_on: [1],
      duration_ms: 30.0,
      output: { selected: [{ code: 'S101' }] },
    },
  ],
  attention_points: ['1 salle écartée : pas de caméra.'],
  requires_human_approval: true,
  payload: {},
  trace: [{ at: '2031-04-15T08:00:00Z', event: 'plan_created' }],
  llm_mode: 'offline',
};

describe('OrchestratorComponent', () => {
  let component: OrchestratorComponent;
  let fixture: ComponentFixture<OrchestratorComponent>;
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [OrchestratorComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(OrchestratorComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  /** Consume the plan-history GET issued by ngOnInit / loadPlans(). */
  function flushPlanHistory(): void {
    const req = http.expectOne(
      (r) => r.method === 'GET' && r.url === `${environment.apiUrl}/agents/plans`
    );
    req.flush({ total: 0, items: [] });
  }

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('should request a plan and render the steps', () => {
    fixture.detectChanges();
    flushPlanHistory();

    component.requestForm.patchValue({ text: 'Organise un examen' });
    component.generatePlan();

    const req = http.expectOne(`${environment.apiUrl}/agents/plans`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body.text).toBe('Organise un examen');
    req.flush(PLAN);

    expect(component.plan()?.plan_id).toBe('plan-1');
    expect(component.plan()?.steps.length).toBe(2);

    fixture.detectChanges();
    const steps = fixture.nativeElement.querySelector('[data-testid="plan-steps"]');
    expect(steps.textContent).toContain('room_agent');
    expect(steps.textContent).toContain('select_rooms');
  });

  it('should approve the plan through the API', () => {
    fixture.detectChanges();
    flushPlanHistory();
    component.plan.set(PLAN);
    component.comment.set('Plan validé');

    component.approve('approve');

    const req = http.expectOne(`${environment.apiUrl}/agents/plans/plan-1/approval`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body.decision).toBe('approve');
    req.flush({ ...PLAN, status: 'approved' });
    flushPlanHistory();

    expect(component.plan()?.status).toBe('approved');
  });

  it('should execute the plan through the API', () => {
    fixture.detectChanges();
    flushPlanHistory();
    component.plan.set({ ...PLAN, status: 'approved' });

    component.execute();

    const req = http.expectOne(`${environment.apiUrl}/agents/plans/plan-1/execute`);
    expect(req.request.method).toBe('POST');
    req.flush({ ...PLAN, status: 'completed' });
    flushPlanHistory();

    expect(component.plan()?.status).toBe('completed');
  });

  it('should surface an API error', () => {
    fixture.detectChanges();
    flushPlanHistory();

    component.generatePlan();

    const req = http.expectOne(`${environment.apiUrl}/agents/plans`);
    req.flush(
      { error: { code: 'INTERNAL_ERROR', message: 'échec' } },
      { status: 500, statusText: 'Server Error' }
    );

    expect(component.error()).toBe('échec');
    expect(component.loading()).toBe(false);
  });

  it('should map the step status to a colour class', () => {
    expect(component.statusClass('succeeded')).toContain('green');
    expect(component.statusClass('failed')).toContain('red');
    expect(component.statusClass('pending')).toContain('slate');
  });
});
