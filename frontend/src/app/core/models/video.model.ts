/* Video intelligence models. */
export interface VideoEvidenceView {
  id: string;
  video_id: string;
  incident_id: string | null;
  timestamp_seconds: number;
  timestamp_label: string;
  detector: 'optical_flow_shift' | 'second_presence' | string;
  confidence: number;
  has_snapshot: boolean;
  metadata: Record<string, unknown>;
}

export interface VideoAssetView {
  id: string;
  session_id: string | null;
  exam_id: string | null;
  file_size_bytes: number;
  duration_seconds: number | null;
  status: 'pending' | 'processing' | 'ready' | 'failed';
  error_message: string | null;
  created_at: string;
}

export interface VideoSummaryFinding {
  indicator: string;
  count: number;
  first_seen: string | null;
  last_seen: string | null;
}

export interface VideoSummaryEvent {
  timestamp: string;
  seconds: number;
  indicator: string;
  confidence: number;
  source?: string;
  object?: string | null;
}

export interface VideoSummary {
  video_id?: string;
  session_id?: string;
  summary: string;
  risk_level: 'low' | 'medium' | 'high';
  counts: Record<string, number>;
  key_findings: VideoSummaryFinding[];
  timeline: VideoSummaryEvent[];
  recommendations: string[];
  privacy: string;
  provider: string;
  fallback: boolean;
  event_count: number;
  generated_at: string;
}

export interface LiveFrameResponse {
  video_id: string;
  session_id: string;
  events: VideoEvidenceView[];
  cv_backend: string;
}

export interface RealtimeAlert {
  type: string;
  session_id?: string;
  video_id?: string;
  incident_id?: string;
  indicator?: string;
  timestamp?: string;
  cv_backend?: string;
  items?: VideoEvidenceView[];
}
