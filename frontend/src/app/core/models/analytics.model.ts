/* Models for supervisor analytics. */
export interface InstitutionOverview {
  students: number;
  courses: number;
  mock_attempts: number;
  tutor_sessions: number;
  average_score: number | null;
  privacy: string;
}

export interface AdvisoryIndicator {
  indicator: string;
  level: 'low' | 'medium' | 'high';
  explanation: string;
  evidence: Record<string, unknown>;
  advisory: boolean;
}

export interface CourseAnalytics {
  course_id: string;
  course_code: string;
  course_title: string;
  students_with_attempt: number;
  attempts: number;
  average_score: number | null;
  first_try_average?: number | null;
  concepts: Array<{ concept: string; average: number; students: number }>;
  indicators: AdvisoryIndicator[];
  support_suggestion: string;
  privacy: string;
}

export interface CourseComparisonRow {
  course_id: string;
  course_code: string;
  course_title: string;
  average_score: number | null;
  attempts: number;
  students_with_attempt: number;
  weak_concepts: number;
  indicators: string[];
}

export interface SupportStudent {
  user_id: string;
  average_mastery: number;
  concepts_tracked: number;
  trend: 'improving' | 'declining' | 'stable';
  reason: string;
  advisory: boolean;
}

export interface TrendPoint {
  date: string;
  course: string;
  score: number;
  max: number;
  ratio: number;
}

export interface StudentTrend {
  user_id: string;
  attempts: number;
  series: TrendPoint[];
  trend: 'improving' | 'declining' | 'stable';
  mastery_estimate: number;
}
