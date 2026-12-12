/* Frontend service for the orchestrator: plans, approval, execution and trace. */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AgentPlan, AgentPlanList, TraceEvent } from '../models/agent-plan.model';

export interface AgentPlanCreate {
  intent?: string;
  text: string;
  payload: Record<string, unknown>;
}

export interface AgentPlanApproval {
  decision: 'approve' | 'reject';
  comment?: string;
}

@Injectable({ providedIn: 'root' })
export class AgentsService {
  private http = inject(HttpClient);
  private readonly apiUrl = `${environment.apiUrl}/agents`;

  createPlan(request: AgentPlanCreate): Observable<AgentPlan> {
    return this.http.post<AgentPlan>(`${this.apiUrl}/plans`, request);
  }

  listPlans(): Observable<AgentPlanList> {
    return this.http.get<AgentPlanList>(`${this.apiUrl}/plans`);
  }

  getPlan(planId: string): Observable<AgentPlan> {
    return this.http.get<AgentPlan>(`${this.apiUrl}/plans/${planId}`);
  }

  getTrace(planId: string): Observable<{ plan_id: string; trace: TraceEvent[] }> {
    return this.http.get<{ plan_id: string; trace: TraceEvent[] }>(
      `${this.apiUrl}/plans/${planId}/trace`
    );
  }

  approve(planId: string, approval: AgentPlanApproval): Observable<AgentPlan> {
    return this.http.post<AgentPlan>(`${this.apiUrl}/plans/${planId}/approval`, approval);
  }

  execute(planId: string): Observable<AgentPlan> {
    return this.http.post<AgentPlan>(`${this.apiUrl}/plans/${planId}/execute`, {});
  }
}
