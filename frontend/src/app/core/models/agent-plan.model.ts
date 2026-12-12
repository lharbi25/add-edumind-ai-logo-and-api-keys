export type StepStatus =
  | 'pending'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'awaiting_approval'
  | 'skipped'
  | 'rejected'
  | 'cancelled';

export interface PlanStep {
  id: number;
  agent: string;
  action: string;
  description: string;
  status: StepStatus;
  requires_approval: boolean;
  depends_on: number[];
  started_at?: string | null;
  finished_at?: string | null;
  duration_ms?: number | null;
  output?: Record<string, unknown> | null;
  error?: { code: string; message: string; details?: unknown } | null;
}

export interface TraceEvent {
  at: string;
  event: string;
  step_id?: number | null;
  agent?: string | null;
  action?: string | null;
  status?: string | null;
  detail?: Record<string, unknown> | null;
}

export interface AgentPlan {
  plan_id: string;
  intent: string;
  request_text: string;
  status: string;
  steps: PlanStep[];
  attention_points: string[];
  requires_human_approval: boolean;
  payload: Record<string, unknown>;
  trace: TraceEvent[];
  created_by?: string | null;
  approved_by?: string | null;
  approval_comment?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  llm_mode: string;
}

export interface AgentPlanList {
  total: number;
  items: AgentPlan[];
}
