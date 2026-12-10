export type Role = 'employee' | 'manager'

export type LibraryType = 'TEST_CASE' | 'PRODUCT' | 'QUALITY'

export interface KnowledgeSection {
  id: number | string
  title: string
  level: number
  sequence: number
  content?: string
  children: KnowledgeSection[]
}

export interface KnowledgeChunk {
  id: number | string
  sequence: number
  chunk_type: string
  content: string
  source_locator: string
  heading_level?: number | null
  section_title?: string | null
}

export interface KnowledgeDocument {
  id: number | string
  title: string
  filename: string
  library_type: LibraryType
  library_label: string
  status: string
  content_type?: string
  doc_date?: string | null
  created_at: string
  download_url: string
  sections?: KnowledgeSection[]
  chunks?: KnowledgeChunk[]
}

export interface KnowledgeHit {
  document_id: number | string
  title: string
  library_type: LibraryType
  section_title: string
  snippet: string
  source_locator: string
  score: number
}

export interface KnowledgeTask {
  id: number | string
  task_type: 'IMPORT_REVIEW' | 'MATERIAL_SUPPLEMENT' | 'JOB_STANDARD_REVIEW' | string
  status: string
  document_id?: number | string | null
  case_id?: number | string | null
  feedback_id?: number | string | null
  job_standard_id?: number | string | null
  problem_detail?: string
  solution?: string
  comments?: string
  created_at: string
  decided_at?: string | null
  case?: FaultCase | null
  document?: KnowledgeDocument | null
  feedback?: Record<string, unknown> | null
  session?: DiagnosisSession | null
  job_standard?: { id: number | string; title: string; original_filename: string; status: string } | null
}

export interface JobStandard {
  id: number | string
  title: string
  original_filename: string
  content_type: string
  size: number
  status: string
  created_at: string
  preview_url: string
  download_url: string
}

export interface InspectionFileRecord {
  id: number | string
  session_id: number | string
  message_id?: number | string | null
  filename: string
  size: number
  created_at: string
  download_url: string
}

export interface InspectionMessage {
  id: number | string
  session_id: number | string
  turn_no: number
  role: 'USER' | 'ASSISTANT'
  content: string
  result?: {
    title?: string
    scope?: string
    items?: Array<Record<string, string>>
    references?: Array<Record<string, unknown>>
    file?: InspectionFileRecord
  } | null
  status: string
  error?: string | null
  created_at: string
  files: InspectionFileRecord[]
}

export interface InspectionSession {
  id: number | string
  user_id: number | string
  title: string
  status: string
  messages: InspectionMessage[]
  created_at: string
  updated_at: string
}

export interface User {
  id: number | string
  username: string
  display_name: string
  role: Role
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: User
}

export interface Capabilities {
  llm: boolean
  vlm: boolean
  embedding: boolean
  internet: boolean
  search_mode: string
  storage_mode: string
  queue_mode: string
  messages: string[]
}

export interface FileRecord {
  id: number | string
  filename?: string
  original_filename?: string
  content_type?: string
  size?: number
  [key: string]: unknown
}

export interface CaseStep {
  sequence: number
  action: string
  expected: string
  risk_level: 'S1' | 'S2' | 'S3' | string
}

export type CaseStatus = 'DRAFT' | 'PENDING_REVIEW' | 'PUBLISHED' | 'REJECTED' | 'ARCHIVED' | string

export interface FaultCase {
  id: number | string
  case_no: string
  title: string
  fault_type: string
  fault_name: string
  error_codes: string[]
  device_models: string[]
  processes: string[]
  symptoms: string[]
  causes: string[]
  steps: CaseStep[]
  resolution_result: string
  verified: boolean
  source_document_id?: number | string | null
  source_locator?: string | null
  status: CaseStatus
  version: number
  created_at: string
  updated_at: string
}

export type CasePayload = Omit<FaultCase, 'id' | 'case_no' | 'status' | 'version' | 'created_at' | 'updated_at' | 'verified'> & {
  case_no?: string
  verified?: boolean
}

export interface SimilarCase {
  id?: number | string
  case_id?: number | string
  case_no?: string
  title?: string
  fault_type?: string
  fault_name?: string
  similarity?: number
  score?: number
  verified?: boolean
  verification_status?: string
  status?: string
  resolution_result?: string
  [key: string]: unknown
}

export interface SourceReference {
  document_id?: number | string
  id?: number | string
  chunk_id?: number | string
  title?: string
  document_name?: string
  locator?: string
  source_locator?: string
  excerpt?: string
  content?: string
  snippet?: string
  [key: string]: unknown
}

export interface FaultIdentification {
  fault_type?: string
  fault_name?: string
  confidence?: number
  description?: string
  [key: string]: unknown
}

export interface SupplementaryReference {
  document_id: number | string
  chunk_id?: number | string
  library_type: LibraryType
  title: string
  section_title: string
  snippet: string
  source_locator: string
  score: number
}

export interface DiagnosisResult {
  answer_type: 'EVIDENCE_ONLY' | 'AI_ASSISTED' | string
  search_mode: string
  fault_identification?: string | FaultIdentification | null
  similar_cases: SimilarCase[]
  steps: CaseStep[]
  sources: SourceReference[]
  supplementary_references?: SupplementaryReference[]
  safety_notice?: string | string[] | null
  capability_message?: string | null
  clarification?: { key: string; question: string } | null
  [key: string]: unknown
}

export interface DiagnosisMessage {
  id: number | string
  session_id: number | string
  turn_no: number
  role: 'USER' | 'ASSISTANT'
  content: string
  result: DiagnosisResult | null
  status: string
  error: string | null
  created_at: string
}

export interface DiagnosisSession {
  id: number | string
  status: string
  input_text?: string
  device_code?: string
  device_model?: string
  process_name?: string
  software_version?: string
  attachment_ids?: Array<number | string>
  messages: DiagnosisMessage[]
  result?: DiagnosisResult | null
  evidence?: unknown
  feedbacks?: Array<Record<string, unknown>>
  fault_event_id?: number | string | null
  created_at?: string
  updated_at?: string
  [key: string]: unknown
}

export interface SessionPayload {
  input_text: string
  attachment_ids: Array<number | string>
  device_code: string
  device_model: string
  process_name: string
  software_version: string
}

export type FeedbackStatus = 'RESOLVED' | 'PARTIAL' | 'UNRESOLVED'

export interface FeedbackPayload {
  status: FeedbackStatus
  issue_type: 'TEST' | 'MATERIAL_OTHER'
  search_resolved: boolean
  problem_detail: string
  solution: string
  actual_cause: string
  actual_steps: string
  duration_minutes?: number | null
  attachment_ids: Array<number | string>
  used_case_ids: Array<number | string>
  high_risk_executed: boolean
  technical_confirmer: string
  submit_for_review: boolean
}

export interface DocumentChunk {
  id?: number | string
  sequence?: number
  content?: string
  text?: string
  locator?: string
  source_locator?: string
  [key: string]: unknown
}

export interface DocumentDetail {
  id: number | string
  title?: string
  filename?: string
  metadata?: Record<string, unknown>
  chunks: DocumentChunk[]
  [key: string]: unknown
}

export interface ImportItem {
  id?: number | string
  filename?: string
  original_filename?: string
  status: string
  error?: string | null
  error_message?: string | null
  case_id?: number | string | null
  case_no?: string | null
  [key: string]: unknown
}

export interface ImportTask {
  id: number | string
  status: string
  total: number
  completed: number
  succeeded: number
  failed: number
  items: ImportItem[]
  [key: string]: unknown
}

export interface ReviewTask {
  id: number | string
  status?: string
  session_id?: number | string
  feedback_id?: number | string
  candidate_case_id?: number | string | null
  session?: DiagnosisSession | null
  feedback?: Record<string, unknown> | null
  candidate_case?: FaultCase | null
  created_at?: string
  comments?: string
  [key: string]: unknown
}

export interface AnalyticsItem {
  name?: string
  label?: string
  fault_name?: string
  fault_type?: string
  device_code?: string
  device_model?: string
  process_name?: string
  month?: string
  count?: number
  total_events?: number
  total?: number
  resolved_events?: number
  resolved?: number
  value?: number
  [key: string]: unknown
}

export interface FaultAnalytics {
  total_events: number
  resolved_events: number
  resolution_rate: number
  by_fault_type: AnalyticsItem[]
  by_device: AnalyticsItem[]
  by_process: AnalyticsItem[]
  monthly: AnalyticsItem[]
  top_faults: AnalyticsItem[]
  [key: string]: unknown
}

export interface AlertItem {
  id: number | string
  title?: string
  message?: string
  description?: string
  level?: string
  severity?: string
  status?: string
  device_code?: string
  fault_event_id?: number | string
  created_at?: string
  [key: string]: unknown
}
