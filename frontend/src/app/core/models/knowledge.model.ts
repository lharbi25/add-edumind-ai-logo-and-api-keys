/* Models for the Academic Knowledge Engine. */
export interface KnowledgeDocument {
  id: string;
  course_id: string;
  title: string;
  file_type: string;
  file_size_bytes: number;
  status: 'pending' | 'processing' | 'ready' | 'failed';
  chunk_count: number;
  checksum_sha256: string | null;
  created_at: string;
  job: {
    status: string;
    attempts: number;
    progress: number;
    error_message: string | null;
  } | null;
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page: number | null;
  content: string;
  score: number;
  channel: 'vector' | 'text';
}

export interface SearchResponse {
  course_id: string;
  query: string;
  mode: string;
  total: number;
  items: SearchResult[];
}

export interface Citation {
  chunk_id: string;
  document_title: string;
  page: number | null;
  snippet: string;
  score: number;
}

export interface AskResponse {
  course_id: string;
  question: string;
  answer: string;
  citations: Citation[];
  grounding: {
    retrieved_chunks: number;
    refusal_without_sources: boolean;
    extractive: boolean;
  };
}

export interface ProcessingJobView {
  id: string;
  job_type: 'document_ingestion' | 'video_analysis';
  ref_id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  attempts: number;
  max_attempts: number;
  progress: number;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}
