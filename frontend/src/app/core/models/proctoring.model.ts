/* Models for the proctoring review console. */
export interface ProctoringIncident {
  id: string;
  session_id: string;
  exam_id: string | null;
  exam_title: string | null;
  room_code: string | null;
  type: string;
  severity: string;
  confidence: number | null;
  clip_ref: string | null;
  seat_label: string | null;
  status: 'pending' | 'confirmed' | 'dismissed';
  reviewer_id: string | null;
  reviewed_at: string | null;
  created_at: string | null;
  decision_comment?: string | null;
  allowed_decisions?: string[];
}

export interface ProctoringSession {
  id: string;
  exam_id: string;
  room_code: string | null;
  source: string;
  retention_until: string;
  started_at: string | null;
  ended_at: string | null;
  pending_incidents: number;
  created_at: string | null;
}

export interface SessionReport {
  exam_id: string;
  exam_title: string;
  total_incidents: number;
  sessions: number;
  by_type: Record<string, number>;
  by_room: Record<string, number>;
  by_status: Record<string, number>;
  privacy: string;
}

export interface ExamOption {
  id: string;
  title: string;
}
