/* Models for the student learning loop. */
export interface Course {
  id: string;
  code: string;
  title: string;
  description: string | null;
  documents: number;
}

export interface QaPair {
  question: string;
  answer: string;
}

export interface Flashcard {
  front: string;
  back: string;
}

export interface CourseSummary {
  course_id: string;
  course_code: string;
  course_title: string;
  key_concepts: string[];
  qa: QaPair[];
  flashcards: Flashcard[];
  sources: string[];
  generation: {
    provider: string;
    grounded_in_documents: number;
    generated_at: string;
  } | null;
}

export interface MockQuestion {
  id: string;
  type: 'mcq' | 'open';
  text: string;
  options: string[] | null;
  weight: number;
  concept: string | null;
  source: string | null;
}

export interface MockExam {
  id: string;
  course_id: string;
  title: string;
  blueprint: { mcq: number; open: number; total: number; from_past_exams?: number };
  questions: MockQuestion[];
  created_at: string;
}

export interface QuestionFeedback {
  question_id: string;
  type: string;
  text: string;
  submitted: unknown;
  correct: boolean;
  earned: number;
  max: number;
  justification: string;
}

export interface MockAttempt {
  id: string;
  mock_exam_id: string;
  user_id: string;
  score: number | null;
  max_score: number | null;
  feedback: QuestionFeedback[];
  weaknesses: string[];
  recommendation: string | null;
  created_at: string;
}

export interface AttemptSummary {
  id: string;
  mock_exam_id: string;
  score: number | null;
  max_score: number | null;
  weaknesses: string[];
  recommendation: string | null;
  created_at: string;
}

export interface ProgressConcept {
  course_code: string | null;
  concept: string;
  score: number;
  updated_at: string | null;
}

export interface LearningProgress {
  user_id: string;
  overall_mastery: number;
  concepts: ProgressConcept[];
  weaknesses: string[];
  recommendation: string;
  attempts: Array<{
    attempt_id: string;
    score: number | null;
    max_score: number | null;
    weaknesses: string[];
    created_at: string;
  }>;
}
