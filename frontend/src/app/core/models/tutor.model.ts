/* Models for the Personal AI Tutor. */
export interface TutorCitation {
  chunk_id?: string;
  document_title: string;
  page: number | null;
  snippet: string;
  score?: number;
}

export interface TutorMessage {
  id: string;
  role: 'student' | 'tutor' | 'system';
  content: string;
  citations: TutorCitation[];
  state_after: string | null;
  created_at: string;
}

export interface TutorConversationView {
  id: string;
  course_id: string;
  assistant_id: string | null;
  title: string;
  socratic_state: 'probe' | 'clarify' | 'confront' | 'scaffold' | 'confirm';
  messages: TutorMessage[];
}

export interface TutorConversationSummary {
  id: string;
  course_id: string;
  assistant_id: string | null;
  title: string;
  socratic_state: string;
  updated_at: string;
  created_at: string;
}

export interface TutorTurnResponse {
  quality: 'correct' | 'partial' | 'wrong' | 'confused' | 'no_response';
  socratic_state: string;
  reply: string;
  citations: TutorCitation[];
  provider?: string | null;
  model?: string | null;
  fallback?: boolean;
}

export interface ReviewPlanConcept {
  concept: string;
  score: number;
  fsrs_rating: number;
  stability_days: number;
  due: string;
}

export interface ReviewPlan {
  course_id: string;
  concepts: ReviewPlanConcept[];
  urgency: {
    forgetting_cost: number;
    urgency: 'none' | 'low' | 'normal' | 'high' | 'critical';
    due_count: number;
    total_cards: number;
    recommendation: string;
  };
}

export interface ExerciseResponse {
  exercise: string;
  target_concept: string;
  grounded: boolean;
  citation: TutorCitation | null;
  student_mastery: number;
  provider?: string | null;
  fallback?: boolean;
}

export interface TeacherAssistantView {
  id: string;
  course_id: string;
  course_code: string | null;
  created_by: string;
  name: string;
  description: string | null;
  difficulty_level: 'beginner' | 'intermediate' | 'advanced';
  teaching_instructions: string | null;
  allowed_capabilities: string[];
  socratic_mode: boolean;
  active: boolean;
  created_at: string;
}
