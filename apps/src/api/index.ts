import { apiClient, asArray } from './client'
import type {
  AlertItem,
  Capabilities,
  CasePayload,
  DiagnosisSession,
  DocumentDetail,
  FaultAnalytics,
  FaultCase,
  FeedbackPayload,
  FileRecord,
  ImportTask,
  InspectionSession,
  JobStandard,
  KnowledgeDocument,
  KnowledgeHit,
  KnowledgeTask,
  LibraryType,
  LoginResponse,
  ReviewTask,
  SessionPayload,
  User,
} from './types'

export const authApi = {
  async login(username: string, password: string) {
    const { data } = await apiClient.post<LoginResponse>('/auth/login', { username, password })
    return data
  },
  async me() {
    const { data } = await apiClient.get<User>('/auth/me')
    return data
  },
}

export async function getCapabilities() {
  const { data } = await apiClient.get<Capabilities>('/capabilities')
  return { ...data, messages: Array.isArray(data.messages) ? data.messages : [] }
}

export async function uploadFile(file: File) {
  const body = new FormData()
  body.append('file', file)
  const { data } = await apiClient.post<FileRecord>('/files', body)
  return data
}

export async function uploadWordFiles(files: File[], libraryType: LibraryType = 'TEST_CASE') {
  const body = new FormData()
  body.append('library_type', libraryType)
  files.forEach((file) => body.append('files', file))
  const { data } = await apiClient.post<ImportTask>('/imports/word', body)
  return data
}

export async function getImportTask(id: number | string) {
  const { data } = await apiClient.get<ImportTask>(`/imports/${id}`)
  return { ...data, items: Array.isArray(data.items) ? data.items : [] }
}

export const casesApi = {
  async list(params: { query?: string; status?: string; fault_type?: string }) {
    const { data } = await apiClient.get('/cases', { params })
    return asArray<FaultCase>(data)
  },
  async create(payload: CasePayload) {
    const { data } = await apiClient.post<FaultCase>('/cases', payload)
    return data
  },
  async get(id: number | string) {
    const { data } = await apiClient.get<FaultCase>(`/cases/${id}`)
    return data
  },
  async update(id: number | string, payload: CasePayload) {
    const { data } = await apiClient.put<FaultCase>(`/cases/${id}`, payload)
    return data
  },
  async review(id: number | string, action: 'submit' | 'approve' | 'reject', comments = '') {
    const { data } = await apiClient.post(`/cases/${id}/reviews`, { action, comments })
    return data
  },
  async publish(id: number | string) {
    const { data } = await apiClient.post(`/cases/${id}/publish`)
    return data
  },
  async archive(id: number | string) {
    const { data } = await apiClient.post(`/cases/${id}/archive`)
    return data
  },
}

export async function getDocument(id: number | string) {
  const { data } = await apiClient.get<DocumentDetail>(`/documents/${id}`)
  return { ...data, chunks: Array.isArray(data.chunks) ? data.chunks : [] }
}

export const diagnosisApi = {
  async create(payload: SessionPayload) {
    const { data } = await apiClient.post<DiagnosisSession>('/diagnosis/sessions', payload)
    return data
  },
  async analyze(id: number | string) {
    const { data } = await apiClient.post<DiagnosisSession>(`/diagnosis/sessions/${id}/analyze`)
    return data
  },
  async get(id: number | string) {
    const { data } = await apiClient.get<DiagnosisSession>(`/diagnosis/sessions/${id}`)
    return data
  },
  async followUp(id: number | string, text: string) {
    const { data } = await apiClient.post<DiagnosisSession>(`/diagnosis/sessions/${id}/messages`, { input_text: text })
    return data
  },
  async feedback(id: number | string, payload: FeedbackPayload) {
    const { data } = await apiClient.post(`/diagnosis/sessions/${id}/feedback`, payload)
    return data
  },
}

export const reviewApi = {
  async list() {
    const { data } = await apiClient.get('/review-tasks')
    return asArray<ReviewTask>(data)
  },
  async decision(id: number | string, decision: 'APPROVE' | 'REJECT', comments: string) {
    const { data } = await apiClient.post(`/review-tasks/${id}/decision`, { decision, comments })
    return data
  },
}

export async function getFaultAnalytics() {
  const { data } = await apiClient.get<FaultAnalytics>('/analytics/faults')
  return data
}

export const alertsApi = {
  async list() {
    const { data } = await apiClient.get('/alerts')
    return asArray<AlertItem>(data)
  },
  async action(id: number | string, action: 'ACKNOWLEDGE' | 'CLOSE', comment: string) {
    const { data } = await apiClient.post(`/alerts/${id}/actions`, { action, comment })
    return data
  },
}

export async function fetchBlob(url: string) {
  const { data } = await apiClient.get<Blob>(url, { responseType: 'blob' })
  return data
}

export async function downloadBlob(url: string, filename: string) {
  const blob = await fetchBlob(url)
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(objectUrl)
}

export const knowledgeApi = {
  async list(params: { library_type: LibraryType; query?: string; status?: string }) {
    const { data } = await apiClient.get('/knowledge/documents', { params })
    return asArray<KnowledgeDocument>(data)
  },
  async get(id: number | string) {
    const { data } = await apiClient.get<KnowledgeDocument>(`/knowledge/documents/${id}`)
    return { ...data, sections: Array.isArray(data.sections) ? data.sections : [], chunks: Array.isArray(data.chunks) ? data.chunks : [] }
  },
  async search(query: string, library_type?: LibraryType) {
    const { data } = await apiClient.get('/knowledge/search', { params: { query, library_type } })
    return asArray<KnowledgeHit>(data)
  },
}

export const knowledgeTasksApi = {
  async list(status = 'PENDING') {
    const { data } = await apiClient.get('/knowledge-tasks', { params: { status } })
    return asArray<KnowledgeTask>(data)
  },
  async decision(id: number | string, payload: { decision: 'APPROVE' | 'REJECT'; problem_detail?: string; solution?: string; comments?: string }) {
    const { data } = await apiClient.post(`/knowledge-tasks/${id}/decision`, payload)
    return data
  },
}

export const jobStandardsApi = {
  async list(query = '') {
    const { data } = await apiClient.get('/job-standards', { params: { query } })
    return asArray<JobStandard>(data)
  },
  async upload(file: File) {
    const body = new FormData()
    body.append('file', file)
    const { data } = await apiClient.post<JobStandard>('/job-standards', body)
    return data
  },
}

export const inspectionApi = {
  async create(text: string) {
    const { data } = await apiClient.post<InspectionSession>('/inspection/sessions', { input_text: text })
    return data
  },
  async list() {
    const { data } = await apiClient.get('/inspection/sessions')
    return asArray<InspectionSession>(data)
  },
  async get(id: number | string) {
    const { data } = await apiClient.get<InspectionSession>(`/inspection/sessions/${id}`)
    return data
  },
  async followUp(id: number | string, text: string) {
    const { data } = await apiClient.post<InspectionSession>(`/inspection/sessions/${id}/messages`, { input_text: text })
    return data
  },
}
