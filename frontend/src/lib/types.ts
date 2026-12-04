export type Role = "candidate" | "admin";

export interface Profile {
  headline: string | null;
  target_role: string | null;
  experience_level: string | null;
  years_experience: number | null;
  bio: string | null;
  retention_days: number;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  profile: Profile | null;
}

export interface Tokens {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

export interface Skill { name: string; category: string; evidence: string | null }
export interface Entry { kind: "education" | "experience" | "project"; title: string; organization: string | null; period: string | null; description: string | null }

export interface ResumeSummary {
  id: string;
  filename: string;
  file_size: number;
  page_count: number;
  parse_status: string;
  extraction_method: string;
  created_at: string;
  skill_count: number;
}
export interface Resume extends ResumeSummary {
  summary: string | null;
  parse_error: string | null;
  structured_profile: { headline?: string | null; seniority_hint?: string; notes?: string[] };
  skills: Skill[];
  entries: Entry[];
}

export interface InterviewConfig {
  job_role: string;
  experience_level: string;
  category: string;
  difficulty_mode: "adaptive" | "fixed";
  start_difficulty: number;
  duration_minutes: number;
  resume_id: string | null;
  programming_language: string | null;
  custom_focus: string | null;
}

export interface Session {
  id: string;
  status: "created" | "in_progress" | "paused" | "completed" | "abandoned";
  voice_state: VoiceState;
  current_difficulty: number;
  current_topic: string | null;
  provider_mode: string;
  started_at: string | null;
  ended_at: string | null;
  active_seconds: number;
  created_at: string;
  config: InterviewConfig;
  overall_score: number | null;
  question_count: number;
}

export type VoiceState = "IDLE" | "LISTENING" | "TRANSCRIBING" | "THINKING" | "SPEAKING" | "PAUSED" | "ENDED";

export interface Evaluation {
  question_id: string | null;
  score: number;
  correctness: number;
  relevance: number;
  depth: number;
  reasoning: number;
  clarity: number;
  practical: number;
  completeness: number;
  verdict: string;
  strengths: string[];
  weaknesses: string[];
  missing_concepts: string[];
  covered_concepts: string[];
  evidence: { claim: string; quote: string }[];
  feedback: string;
  evaluator: string;
  rubric_version: string;
  is_estimate: boolean;
}

export interface Speech {
  word_count: number;
  words_per_minute: number | null;
  filler_count: number;
  filler_per_100_words: number;
  filler_breakdown: Record<string, number>;
  repeated_words: { word: string; count: number; kind: string }[];
  answer_duration_seconds: number | null;
  speech_duration_seconds: number | null;
  pause_count: number | null;
  total_pause_seconds: number | null;
  longest_pause_seconds: number | null;
  transcription_confidence: number | null;
  quality_flags: string[];
}

export interface Answer {
  id: string;
  transcript: string;
  transcript_confidence: number | null;
  input_mode: "voice" | "text";
  duration_seconds: number | null;
  created_at: string;
  evaluation: Evaluation | null;
  speech: Speech | null;
}

export interface Question {
  id: string;
  sequence: number;
  text: string;
  topic: string;
  difficulty: number;
  question_type: string;
  reference_concepts: string[];
  selection_reason: string;
  asked_at: string;
  answer: Answer | null;
}

export interface Recommendation {
  id: string;
  session_id?: string;
  topic: string;
  priority: number;
  reason: string;
  explanation: string;
  practice_questions: string[];
  revision_tips: string[];
  status: "pending" | "in_progress" | "done";
  created_at?: string;
}

export interface Report {
  session: Session;
  overall_score: number | null;
  technical_score: number | null;
  relevance_score: number | null;
  conceptual_score: number | null;
  problem_solving_score: number | null;
  questions_answered: number;
  summary: string;
  communication: {
    words_per_minute: number | null;
    filler_per_100_words: number | null;
    total_fillers: number;
    avg_answer_seconds: number | null;
    longest_pause_seconds: number | null;
    transcription_confidence: number | null;
    quality_flags: string[];
    answers_measured: number;
    tips: string[];
  };
  topic_scores: { topic: string; score: number; questions: number }[];
  strong_answers: { question_id: string; question: string; topic: string; score: number; feedback: string }[];
  weak_answers: { question_id: string; question: string; topic: string; score: number; feedback: string }[];
  missing_concepts: string[];
  comparison: { previous_score: number | null; recent_average: number | null; delta_vs_previous: number | null; sessions_compared: number };
  generated_by: string;
  is_estimate: boolean;
  demo: boolean;
  recommendations: Recommendation[];
}

export interface Dashboard {
  user_name: string;
  total_interviews: number;
  average_score: number | null;
  topic_performance: { topic: string; score: number; answers: number }[];
  dimension_averages: Record<string, number | null>;
  communication: { words_per_minute: number | null; filler_per_100_words: number | null; avg_answer_seconds: number | null; avg_longest_pause_seconds: number | null; voice_answers: number };
  recent_interviews: { id: string; job_role: string; category: string; status: string; created_at: string; overall_score: number | null; demo: boolean }[];
  recommended_topics: { id: string; topic: string; priority: number; reason: string; status: string }[];
}

export interface Progress {
  series: { session_id: string; date: string; category: string; job_role: string; overall: number | null; technical: number | null; relevance: number | null; conceptual: number | null; problem_solving: number | null; wpm: number | null; fillers_per_100: number | null }[];
  topic_improvement: { topic: string; first: number; latest: number; change: number; attempts: number }[];
  trend: number | null;
}

export interface PublicConfig {
  demo_mode: boolean;
  llm: string;
  stt: string;
  tts_mode: "server" | "browser";
  max_resume_mb: number;
  max_audio_seconds: number;
  privacy: { raw_audio_stored: boolean; resume_pdf_stored: boolean; default_retention_days: number; note: string };
}
