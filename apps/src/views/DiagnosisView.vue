<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import {
  Aim, ArrowRight, ChatDotSquare, CircleCheck, Clock, Document, Files, InfoFilled,
  Plus, Refresh, Search, Upload, WarningFilled,
} from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules, type UploadUserFile } from 'element-plus'
import CapabilityAlert from '@/components/CapabilityAlert.vue'
import CaseSteps from '@/components/CaseSteps.vue'
import SourceDialog from '@/components/SourceDialog.vue'
import { diagnosisApi, uploadFile } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type {
  DiagnosisMessage, DiagnosisSession, FeedbackPayload, FeedbackStatus, SimilarCase, SourceReference,
} from '@/api/types'
import { formatDate, textValue, translateStatus, statusType } from '@/utils/format'
import { isPendingStatus, wait } from '@/utils/polling'

const formRef = ref<FormInstance>()
const form = reactive({ input_text: '', device_code: '', device_model: '', process_name: '', software_version: '' })
const rules: FormRules = { input_text: [{ required: true, message: '请描述故障现象', trigger: 'blur' }, { min: 5, message: '请至少输入 5 个字，包含可识别的现象', trigger: 'blur' }] }
const screenshotFiles = ref<UploadUserFile[]>([])
const session = ref<DiagnosisSession | null>(null)
const selectedMessageId = ref<number | string | null>(null)
const followUpText = ref('')
const followUpSubmitting = ref(false)
const submitting = ref(false)
const analyzing = ref(false)
const analysisError = ref('')
const phase = ref('')
let activeRun = 0

interface DiagnosisTurn {
  turnNo: number
  messages: DiagnosisMessage[]
}

const chatMessages = computed(() => {
  const messages = Array.isArray(session.value?.messages) ? session.value.messages : []
  return [...messages].sort((a, b) => a.turn_no - b.turn_no || (a.role === b.role ? 0 : a.role === 'USER' ? -1 : 1))
})
const messageTurns = computed<DiagnosisTurn[]>(() => {
  const turns: DiagnosisTurn[] = []
  for (const message of chatMessages.value) {
    let turn = turns[turns.length - 1]
    if (!turn || turn.turnNo !== message.turn_no) {
      turn = { turnNo: message.turn_no, messages: [] }
      turns.push(turn)
    }
    turn.messages.push(message)
  }
  return turns
})
const selectedMessage = computed(() => chatMessages.value.find((message) => message.role === 'ASSISTANT' && String(message.id) === String(selectedMessageId.value)) || null)
const displayedResult = computed(() => selectedMessage.value?.result ?? session.value?.result ?? null)
const orderedSteps = computed(() => [...(displayedResult.value?.steps || [])].sort((a, b) => Number(a.sequence) - Number(b.sequence)))
const safetyNotices = computed(() => {
  const notice = displayedResult.value?.safety_notice
  return Array.isArray(notice) ? notice : notice ? [notice] : []
})
const similarCases = computed(() => Array.isArray(displayedResult.value?.similar_cases) ? displayedResult.value.similar_cases : [])
const sources = computed(() => Array.isArray(displayedResult.value?.sources) ? displayedResult.value.sources : [])
const supplementaryReferences = computed(() => (
  Array.isArray(displayedResult.value?.supplementary_references) ? displayedResult.value.supplementary_references : []
))
const isFailed = computed(() => session.value?.status?.toUpperCase() === 'FAILED')

const sourceVisible = ref(false)
const activeSource = ref<SourceReference>({})
function openSource(source: SourceReference) {
  activeSource.value = source
  sourceVisible.value = true
}

const feedbackVisible = ref(false)
const feedbackSubmitting = ref(false)
const feedbackFiles = ref<UploadUserFile[]>([])
const feedback = reactive<FeedbackPayload>({
  status: 'RESOLVED', issue_type: 'TEST', search_resolved: true, problem_detail: '', solution: '',
  actual_cause: '', actual_steps: '', duration_minutes: null,
  attachment_ids: [], used_case_ids: [], high_risk_executed: false,
  technical_confirmer: '', submit_for_review: true,
})
const feedbackStatuses: Array<{ value: FeedbackStatus; label: string }> = [
  { value: 'RESOLVED', label: '已解决' }, { value: 'PARTIAL', label: '部分解决' }, { value: 'UNRESOLVED', label: '未解决' },
]
const issueTypes: Array<{ value: FeedbackPayload['issue_type']; label: string }> = [
  { value: 'TEST', label: '测试问题' }, { value: 'MATERIAL_OTHER', label: '物料及其他问题' },
]

function similarCaseId(item: SimilarCase) {
  return item.case_id ?? item.id
}
function caseScore(item: SimilarCase) {
  const score = Number(item.similarity ?? item.score)
  if (!Number.isFinite(score)) return '—'
  return `${score <= 1 ? (score * 100).toFixed(0) : score.toFixed(0)}%`
}
function faultField(key: 'fault_type' | 'fault_name' | 'description') {
  const identification = displayedResult.value?.fault_identification
  if (!identification || typeof identification === 'string') return ''
  return textValue(identification[key], '')
}
function confidenceText() {
  const identification = displayedResult.value?.fault_identification
  if (!identification || typeof identification === 'string') return ''
  const confidence = Number(identification.confidence)
  return Number.isFinite(confidence) ? `置信度 ${confidence <= 1 ? (confidence * 100).toFixed(1) : confidence.toFixed(1)}%` : ''
}
function isSelectedMessage(message: DiagnosisMessage) {
  return String(selectedMessageId.value) === String(message.id)
}
function canViewMessageResult(message: DiagnosisMessage) {
  return message.role === 'ASSISTANT' && message.status?.toUpperCase() === 'COMPLETED' && !!message.result
}
function selectMessageResult(message: DiagnosisMessage) {
  if (canViewMessageResult(message)) selectedMessageId.value = message.id
}
function selectLatestAssistant() {
  const assistants = chatMessages.value.filter((message) => message.role === 'ASSISTANT')
  selectedMessageId.value = assistants[assistants.length - 1]?.id ?? null
}
function clarificationQuestion(message: DiagnosisMessage) {
  return message.role === 'ASSISTANT' ? message.result?.clarification?.question || '' : ''
}
function feedbackStepsText(value: unknown) {
  if (!Array.isArray(value)) return textValue(value, '')
  return value.map((step, index) => {
    if (typeof step === 'string') return `${index + 1}. ${step.replace(/^\s*\d+[.、)）]\s*/, '')}`
    if (!step || typeof step !== 'object') return ''
    const item = step as Record<string, unknown>
    const action = textValue(item.action, '').replace(/^\s*\d+[.、)）]\s*/, '')
    const expected = textValue(item.expected, '')
    return `${textValue(item.sequence, String(index + 1))}. ${action}${expected ? `，预期：${expected}` : ''}`
  }).filter(Boolean).join('；')
}

function resetDiagnosis() {
  activeRun += 1
  session.value = null
  selectedMessageId.value = null
  followUpText.value = ''
  followUpSubmitting.value = false
  analysisError.value = ''
  submitting.value = false
  analyzing.value = false
  phase.value = ''
  screenshotFiles.value = []
  Object.assign(form, { input_text: '', device_code: '', device_model: '', process_name: '', software_version: '' })
  formRef.value?.clearValidate()
}

async function uploadSelectedFiles(files: UploadUserFile[]) {
  const ids: Array<number | string> = []
  for (const item of files) {
    if (!item.raw) continue
    const uploaded = await uploadFile(item.raw)
    if (uploaded.id === undefined || uploaded.id === null) throw new Error('文件服务未返回附件编号')
    ids.push(uploaded.id)
  }
  return ids
}

async function startDiagnosis() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  const run = ++activeRun
  submitting.value = true
  analyzing.value = false
  analysisError.value = ''
  session.value = null
  selectedMessageId.value = null
  followUpText.value = ''
  followUpSubmitting.value = false
  try {
    phase.value = '正在上传现场截图…'
    const attachmentIds = await uploadSelectedFiles(screenshotFiles.value)
    phase.value = '正在创建诊断会话…'
    const created = await diagnosisApi.create({ ...form, attachment_ids: attachmentIds })
    if (run !== activeRun) return
    session.value = created
    phase.value = '正在检索故障证据并分析…'
    analyzing.value = true
    const analyzed = await diagnosisApi.analyze(created.id)
    if (run !== activeRun) return
    if (analyzed) session.value = analyzed
    await pollSession(created.id, run, true)
  } catch (error) {
    if (run === activeRun) analysisError.value = getApiErrorMessage(error)
  } finally {
    if (run === activeRun) {
      submitting.value = false
      analyzing.value = false
      phase.value = ''
    }
  }
}

async function pollSession(id: number | string, run = activeRun, selectLatest = false) {
  analyzing.value = true
  try {
    let current = await diagnosisApi.get(id)
    if (run !== activeRun) return
    session.value = current
    while (isPendingStatus(current.status)) {
      phase.value = current.status?.toUpperCase() === 'ANALYZING' ? '正在生成有证据支撑的诊断结果…' : '分析任务处理中，正在获取最新状态…'
      await wait(1800)
      current = await diagnosisApi.get(id)
      if (run !== activeRun) return
      session.value = current
    }
    if (selectLatest) selectLatestAssistant()
    if (current.status?.toUpperCase() === 'FAILED') {
      analysisError.value = textValue(current.error, '诊断分析失败，请检查输入或稍后重试')
    }
  } catch (error) {
    if (run === activeRun) analysisError.value = getApiErrorMessage(error)
  } finally {
    if (run === activeRun) { analyzing.value = false; phase.value = '' }
  }
}

async function submitFollowUp() {
  const currentSession = session.value
  const text = followUpText.value.trim()
  if (!currentSession || !text || analyzing.value || submitting.value || followUpSubmitting.value) return
  const run = ++activeRun
  followUpSubmitting.value = true
  analyzing.value = true
  analysisError.value = ''
  phase.value = '正在提交补充信息…'
  try {
    const updated = await diagnosisApi.followUp(currentSession.id, text)
    if (run !== activeRun) return
    session.value = updated
    followUpText.value = ''
    phase.value = '正在分析补充信息…'
    await pollSession(currentSession.id, run, true)
  } catch (error) {
    if (run === activeRun) analysisError.value = getApiErrorMessage(error)
  } finally {
    if (run === activeRun) {
      followUpSubmitting.value = false
      analyzing.value = false
      phase.value = ''
    }
  }
}

async function refreshSession() {
  if (!session.value || analyzing.value) return
  analysisError.value = ''
  await pollSession(session.value.id, ++activeRun)
}

function openFeedback(caseId?: number | string) {
  Object.assign(feedback, {
    status: 'RESOLVED', issue_type: 'TEST', search_resolved: true, problem_detail: '', solution: '',
    actual_cause: '', actual_steps: '', duration_minutes: null,
    attachment_ids: [], used_case_ids: caseId !== undefined ? [caseId] : [], high_risk_executed: false,
    technical_confirmer: '', submit_for_review: true,
  })
  feedbackFiles.value = []
  feedbackVisible.value = true
}

async function submitFeedback() {
  if (!session.value) return
  const unresolved = feedback.status === 'UNRESOLVED'
  if (unresolved && !feedback.problem_detail.trim()) { ElMessage.warning('未解决问题必须填写问题详情'); return }
  if (unresolved && !feedback.solution.trim()) { ElMessage.warning('未解决问题必须填写解决方案'); return }
  if (!unresolved && !feedback.actual_steps.trim()) { ElMessage.warning('请填写实际执行的处置步骤'); return }
  if (feedback.high_risk_executed && !feedback.technical_confirmer.trim()) { ElMessage.warning('执行过高风险操作时，必须填写技术确认人'); return }
  feedbackSubmitting.value = true
  try {
    const attachmentIds = await uploadSelectedFiles(feedbackFiles.value)
    await diagnosisApi.feedback(session.value.id, { ...feedback, attachment_ids: attachmentIds, actual_steps: feedback.actual_steps.trim(), actual_cause: feedback.actual_cause.trim(), problem_detail: feedback.problem_detail.trim(), solution: feedback.solution.trim(), technical_confirmer: feedback.technical_confirmer.trim() })
    const message = unresolved && feedback.issue_type === 'TEST'
      ? '未解决测试问题已生成案例并发布'
      : unresolved
        ? '反馈已提交，已通知管理员补充详情'
        : feedback.submit_for_review ? '反馈已提交，并进入知识审核流程' : '现场反馈已提交'
    ElMessage.success(message)
    feedbackVisible.value = false
    session.value = await diagnosisApi.get(session.value.id)
  } catch (error) {
    ElMessage.error(getApiErrorMessage(error))
  } finally {
    feedbackSubmitting.value = false
  }
}

onBeforeUnmount(() => { activeRun += 1 })
</script>

<template>
  <div class="page diagnosis-page">
    <div class="page-header">
      <div><span class="eyebrow">EVIDENCE-BASED DIAGNOSIS</span><h1>智能故障诊断</h1><p>描述真实现象，检索已验证知识；所有建议均需结合现场条件与安全规程执行。</p></div>
      <div class="header-actions"><el-button v-if="session" :icon="Refresh" :loading="analyzing" @click="refreshSession">刷新状态</el-button><el-button :icon="Plus" @click="resetDiagnosis">新建诊断</el-button></div>
    </div>

    <div class="diagnosis-grid">
      <section class="panel input-panel">
        <div class="panel-header"><div class="panel-title"><el-icon><ChatDotSquare /></el-icon><h2>现场问题描述</h2></div><span class="required-note">* 必填</span></div>
        <div class="panel-body">
          <el-form ref="formRef" :model="form" :rules="rules" label-position="top" :disabled="submitting || analyzing">
            <el-form-item label="故障现象" prop="input_text">
              <el-input v-model="form.input_text" type="textarea" :rows="6" resize="vertical" maxlength="3000" show-word-limit placeholder="请描述报警信息、异常声音/温度、发生时间及已尝试操作…" />
            </el-form-item>
            <div class="form-grid">
              <el-form-item label="设备编号"><el-input v-model.trim="form.device_code" placeholder="如：CNC-01" /></el-form-item>
              <el-form-item label="设备型号"><el-input v-model.trim="form.device_model" placeholder="如：VMC-850" /></el-form-item>
              <el-form-item label="所属工序"><el-input v-model.trim="form.process_name" placeholder="如：精加工" /></el-form-item>
              <el-form-item label="软件版本"><el-input v-model.trim="form.software_version" placeholder="如：V2.3.1" /></el-form-item>
            </div>
            <el-form-item label="现场截图">
              <el-upload v-model:file-list="screenshotFiles" class="screenshot-upload" action="#" :auto-upload="false" list-type="picture-card" accept="image/*" :limit="5">
                <el-icon><Plus /></el-icon><span class="upload-copy">添加截图</span>
                <template #tip><div class="el-upload__tip">最多 5 张；提交时先上传文件。图像能力不可用时仅作附件留存。</div></template>
              </el-upload>
            </el-form-item>
          </el-form>
          <div v-if="analysisError" class="error-state diagnosis-error"><p>{{ analysisError }}</p><el-button size="small" :icon="Refresh" @click="session ? refreshSession() : startDiagnosis()">{{ session ? '重新获取状态' : '重试诊断' }}</el-button></div>
          <el-button class="analyze-button" type="primary" size="large" :loading="submitting || analyzing" :disabled="!form.input_text.trim()" @click="startDiagnosis">
            <el-icon v-if="!submitting && !analyzing"><Search /></el-icon>{{ submitting || analyzing ? phase || '分析处理中…' : session ? '重新创建并分析' : '创建会话并分析' }}<el-icon v-if="!submitting && !analyzing"><ArrowRight /></el-icon>
          </el-button>
          <div class="input-footnote"><el-icon><InfoFilled /></el-icon>系统不会以生成内容替代原始证据；无匹配知识时将明确返回无结果。</div>
        </div>
      </section>

      <section class="result-column">
        <div v-if="!session && !submitting" class="panel initial-state">
          <div class="initial-icon"><el-icon><Aim /></el-icon></div>
          <h2>等待现场故障信息</h2><p>提交描述后，这里将展示故障识别、相似案例、处置步骤和来源证据。</p>
          <div class="process-hints"><span><i>01</i>检索知识证据</span><b /><span><i>02</i>生成风险步骤</span><b /><span><i>03</i>现场反馈闭环</span></div>
        </div>

        <div v-else-if="submitting && !session" class="panel analysis-loading" v-loading="true" element-loading-text="正在上传附件并创建会话">
          <div class="loading-visual"><el-icon><Files /></el-icon></div><h2>正在准备诊断任务</h2><p>{{ phase }}</p>
        </div>

        <template v-else-if="session">
          <div class="panel session-summary">
            <div class="session-main"><span class="session-label">诊断会话</span><strong class="mono">#{{ session.id }}</strong><el-tag size="small" :type="statusType(session.status)">{{ translateStatus(session.status) }}</el-tag></div>
            <div class="session-device"><span>{{ session.device_code || '未填写设备编号' }}</span><i>·</i><span>{{ session.device_model || '未填写型号' }}</span><i>·</i><span>{{ session.process_name || '未填写工序' }}</span></div>
          </div>

          <section v-if="messageTurns.length" class="panel chat-panel">
            <div class="panel-header">
              <div class="panel-title"><el-icon><ChatDotSquare /></el-icon><h2>对话记录</h2></div>
              <el-tag size="small" effect="plain">{{ messageTurns.length }} 轮</el-tag>
            </div>
            <div class="chat-history">
              <section v-for="turn in messageTurns" :key="turn.turnNo" class="chat-turn">
                <div class="chat-turn-heading">第 {{ turn.turnNo }} 轮</div>
                <div v-for="message in turn.messages" :key="String(message.id)" class="message-row" :class="[message.role.toLowerCase(), { 'is-selected': message.role === 'ASSISTANT' && isSelectedMessage(message) }]">
                  <div class="message-bubble">
                    <div class="message-meta">
                      <strong>{{ message.role === 'USER' ? '用户' : '诊断助手' }}</strong>
                      <time :datetime="message.created_at">{{ formatDate(message.created_at) }}</time>
                      <el-tag v-if="message.role === 'ASSISTANT'" size="small" :type="statusType(message.status)" effect="plain">{{ translateStatus(message.status) }}</el-tag>
                    </div>
                    <p v-if="message.content" class="message-content">{{ message.content }}</p>
                    <p v-if="clarificationQuestion(message) && clarificationQuestion(message) !== message.content" class="message-clarification">{{ clarificationQuestion(message) }}</p>
                    <div v-if="message.role === 'ASSISTANT' && isPendingStatus(message.status)" class="message-progress"><el-icon class="is-loading"><Refresh /></el-icon><span>正在分析补充信息，请稍候…</span></div>
                    <p v-if="message.role === 'ASSISTANT' && message.status?.toUpperCase() === 'FAILED'" class="message-error">{{ textValue(message.error, '本轮分析失败，请刷新状态或稍后重试') }}</p>
                    <p v-if="message.role === 'ASSISTANT' && message.status?.toUpperCase() === 'COMPLETED' && !message.result" class="message-empty">本轮未返回可用诊断结果。</p>
                    <div v-if="canViewMessageResult(message)" class="message-actions">
                      <el-button size="small" :type="isSelectedMessage(message) ? 'primary' : 'default'" :aria-pressed="isSelectedMessage(message)" @click="selectMessageResult(message)">{{ isSelectedMessage(message) ? '正在查看本轮结果' : '查看本轮结果' }}</el-button>
                    </div>
                  </div>
                </div>
              </section>
            </div>
          </section>

          <section class="panel follow-up-panel">
            <div class="panel-header"><div class="panel-title"><el-icon><ChatDotSquare /></el-icon><h3>补充情况，继续诊断</h3></div><el-tag size="small" effect="plain">多轮诊断</el-tag></div>
            <div class="panel-body">
              <el-input v-model="followUpText" type="textarea" :rows="3" resize="vertical" maxlength="3000" :disabled="analyzing || submitting || followUpSubmitting" placeholder="如：已重新插紧网线，但仍提示通信失败" />
              <div class="follow-up-footer">
                <span>{{ analyzing ? '正在分析，完成后将自动切换到最新一轮结果。' : '可补充处理结果或回答澄清问题，新结果生成后自动展示。' }}</span>
                <el-button type="primary" :loading="followUpSubmitting" :disabled="analyzing || submitting || !followUpText.trim()" @click="submitFollowUp">发送补充</el-button>
              </div>
            </div>
          </section>

          <div v-if="analyzing && !displayedResult" class="panel analysis-loading" v-loading="true" :element-loading-text="phase || '分析处理中'">
            <div class="loading-visual pulse"><el-icon><Search /></el-icon></div><h2>正在分析故障证据</h2><p>轮询真实任务状态，结果生成后自动展示。</p>
          </div>

          <div v-else-if="isFailed && !displayedResult" class="panel"><div class="state-block"><el-empty description="本次分析失败"><template #default><p class="empty-detail">{{ analysisError || '后端任务返回失败状态，请检查服务日志后重试。' }}</p><el-button type="primary" :icon="Refresh" @click="refreshSession">刷新任务状态</el-button></template></el-empty></div></div>

          <template v-else-if="displayedResult">
            <div class="panel result-panel">
              <div class="result-topline">
                <div><span class="eyebrow">DIAGNOSIS RESULT</span><h2>诊断分析结果</h2></div>
                <div class="result-tags"><el-tag :type="displayedResult.answer_type === 'AI_ASSISTED' ? 'primary' : 'success'" effect="dark">{{ displayedResult.answer_type === 'AI_ASSISTED' ? 'AI 辅助分析' : displayedResult.answer_type === 'EVIDENCE_ONLY' ? '仅证据回答' : displayedResult.answer_type }}</el-tag><el-tag effect="plain">{{ displayedResult.search_mode || '未知检索模式' }}</el-tag></div>
              </div>
              <div class="panel-body result-body">
                <CapabilityAlert compact :extra-message="displayedResult.capability_message || ''" />

                <section class="result-section fault-section">
                  <div class="section-heading"><span>01</span><h3>故障识别</h3><small v-if="confidenceText()">{{ confidenceText() }}</small></div>
                  <div v-if="displayedResult.fault_identification" class="fault-identification">
                    <template v-if="typeof displayedResult.fault_identification === 'string'"><strong>{{ displayedResult.fault_identification }}</strong></template>
                    <template v-else><strong>{{ faultField('fault_name') || '未明确故障名称' }}</strong><el-tag v-if="faultField('fault_type')" size="small" effect="plain">{{ faultField('fault_type') }}</el-tag><p v-if="faultField('description')">{{ faultField('description') }}</p></template>
                  </div>
                  <el-alert v-else title="现有证据不足以明确具体故障，请结合相似案例与现场检查进一步确认。" type="info" :closable="false" show-icon />
                </section>

                <section class="result-section">
                  <div class="section-heading"><span>02</span><h3>相似案例</h3><small>{{ similarCases.length }} 条检索结果</small></div>
                  <div v-if="similarCases.length" class="similar-list">
                    <article v-for="(item, index) in similarCases" :key="String(similarCaseId(item) || index)" class="similar-item">
                      <div class="similar-rank">{{ String(index + 1).padStart(2, '0') }}</div>
                      <div class="similar-content"><div class="similar-title"><strong>{{ item.title || item.fault_name || '未命名案例' }}</strong><span class="similarity">匹配度 {{ caseScore(item) }}</span></div><div class="similar-meta"><span class="mono">{{ item.case_no || `案例 #${similarCaseId(item) || '—'}` }}</span><span>{{ item.fault_type || item.fault_name || '未分类' }}</span><el-tag size="small" :type="item.verified ? 'success' : 'warning'" effect="plain">{{ item.verification_status || (item.verified ? '已验证' : '待验证') }}</el-tag></div><p v-if="item.resolution_result">{{ item.resolution_result }}</p></div>
                      <el-button size="small" @click="openFeedback(similarCaseId(item))">采用并反馈</el-button>
                    </article>
                  </div>
                  <el-empty v-else description="未检索到相似案例，请勿套用未验证处置方案" :image-size="68" />
                </section>

                <section class="result-section">
                  <div class="section-heading"><span>03</span><h3>有序处置步骤</h3><small>S1 常规 · S2 防护 · S3 高风险</small></div>
                  <CaseSteps :steps="orderedSteps" empty-text="证据中没有可输出的处置步骤，请联系技术人员" />
                  <div v-if="safetyNotices.length" class="safety-notice"><div><el-icon><WarningFilled /></el-icon><strong>安全提醒</strong></div><p v-for="notice in safetyNotices" :key="notice">{{ notice }}</p></div>
                </section>

                <section class="result-section source-section">
                  <div class="section-heading"><span>04</span><h3>来源与证据定位</h3><small>点击读取原始文档</small></div>
                  <div v-if="sources.length" class="source-list">
                    <button v-for="(source, index) in sources" :key="String(source.chunk_id || source.id || index)" @click="openSource(source)"><span class="document-icon"><el-icon><Document /></el-icon></span><span class="source-copy"><strong>{{ source.title || source.document_name || `文档 ${source.document_id || source.id || index + 1}` }}</strong><small>{{ source.locator || source.source_locator || '查看文档分块与元数据' }}</small><p v-if="source.excerpt || source.content || source.snippet">{{ source.excerpt || source.content || source.snippet }}</p></span><el-icon class="source-arrow"><ArrowRight /></el-icon></button>
                  </div>
                  <el-empty v-else description="本次结果未返回可定位的来源，请谨慎采用结论" :image-size="68" />
                </section>

                <section v-if="supplementaryReferences.length" class="result-section source-section">
                  <div class="section-heading"><span>05</span><h3>补充参考</h3><small>产品知识与质量历史，仅作辅助</small></div>
                  <div class="source-list">
                    <article v-for="(item, index) in supplementaryReferences" :key="String(item.chunk_id || index)" class="supplementary-item">
                      <div class="supplementary-meta"><el-tag size="small" effect="plain">{{ item.library_type === 'PRODUCT' ? '产品知识' : '质量历史' }}</el-tag><strong>{{ item.title }}</strong><span>{{ item.section_title }}</span></div>
                      <p class="wrap-text">{{ item.snippet }}</p>
                    </article>
                  </div>
                </section>

                <div class="result-actions"><div><el-icon><Clock /></el-icon><span>现场处置完成后，请记录实际结果以帮助验证知识。</span></div><el-button type="primary" :icon="CircleCheck" @click="openFeedback()">提交处置反馈</el-button></div>
              </div>
            </div>
          </template>

          <div v-else class="panel"><div class="state-block"><el-empty description="本次诊断未返回可用结果"><template #default><p class="empty-detail">知识库中没有足够证据支撑结论。请补充故障码、设备型号后重试，或联系技术人员。</p><el-button :icon="Refresh" @click="refreshSession">重新获取结果</el-button></template></el-empty></div></div>

          <div v-if="session.feedbacks?.length" class="panel feedback-history"><div class="panel-header"><h3>已提交反馈</h3><el-tag size="small">{{ session.feedbacks.length }} 条</el-tag></div><div class="panel-body"><div v-for="(item, index) in session.feedbacks" :key="index" class="feedback-record"><el-tag size="small" :type="statusType(String(item.status))">{{ translateStatus(String(item.status || '')) }}</el-tag><span>{{ feedbackStepsText(item.actual_steps) || item.actual_cause || '已记录现场处理结果' }}</span><small>{{ formatDate(String(item.created_at || '')) }}</small></div></div></div>
        </template>
      </section>
    </div>

    <SourceDialog v-model="sourceVisible" :document-id="activeSource.document_id ?? activeSource.id" :locator="activeSource.locator || activeSource.source_locator" :title="activeSource.title || activeSource.document_name" />

    <el-dialog v-model="feedbackVisible" title="提交现场处置反馈" width="680px" :close-on-click-modal="false">
      <el-alert title="反馈针对整个诊断会话，用于验证诊断有效性；提交审核后将由管理人员复核候选知识。" type="info" :closable="false" show-icon class="feedback-alert" />
      <el-form :model="feedback" label-position="top">
        <div class="feedback-grid"><el-form-item label="解决状态" required><el-radio-group v-model="feedback.status"><el-radio-button v-for="item in feedbackStatuses" :key="item.value" :value="item.value">{{ item.label }}</el-radio-button></el-radio-group></el-form-item><el-form-item label="实际耗时（分钟）"><el-input-number v-model="feedback.duration_minutes" :min="0" :max="100000" controls-position="right" placeholder="选填" /></el-form-item></div>
        <div class="feedback-grid"><el-form-item label="问题类型" required><el-radio-group v-model="feedback.issue_type"><el-radio-button v-for="item in issueTypes" :key="item.value" :value="item.value">{{ item.label }}</el-radio-button></el-radio-group></el-form-item><el-form-item label="该问题是否采用搜索方式解决" required><el-radio-group v-model="feedback.search_resolved"><el-radio-button :value="true">是</el-radio-button><el-radio-button :value="false">否</el-radio-button></el-radio-group></el-form-item></div>
        <el-form-item v-if="feedback.status === 'UNRESOLVED'" label="问题详情" required><el-input v-model="feedback.problem_detail" type="textarea" :rows="3" placeholder="描述问题现象、现场条件和已排查情况" /></el-form-item>
        <el-form-item v-if="feedback.status === 'UNRESOLVED'" label="解决方案" required><el-input v-model="feedback.solution" type="textarea" :rows="3" placeholder="填写最终解决方案，可按 1. 2. 3. 编号；测试问题提交后直接发布到案例库" /></el-form-item>
        <el-alert v-if="feedback.status === 'UNRESOLVED' && feedback.issue_type === 'TEST'" title="未解决的测试问题将在提交后直接生成并发布案例。" type="warning" :closable="false" show-icon class="feedback-alert" />
        <el-alert v-if="feedback.status === 'UNRESOLVED' && feedback.issue_type === 'MATERIAL_OTHER'" title="物料及其他问题将通知管理员补充详情和解决方案，补充完成后直接发布。" type="info" :closable="false" show-icon class="feedback-alert" />
        <el-form-item label="实际故障原因"><el-input v-model="feedback.actual_cause" type="textarea" :rows="2" placeholder="记录现场最终确认的原因；未查明可留空" /></el-form-item>
        <el-form-item label="实际执行步骤" :required="feedback.status !== 'UNRESOLVED'"><el-input v-model="feedback.actual_steps" type="textarea" :rows="4" placeholder="按顺序记录真实执行的操作与结果" /></el-form-item>
        <el-form-item v-if="similarCases.length" label="本次使用的案例"><el-checkbox-group v-model="feedback.used_case_ids"><el-checkbox v-for="(item, index) in similarCases" :key="String(similarCaseId(item) || index)" :value="similarCaseId(item)">{{ item.case_no || item.title || `案例 ${index + 1}` }}</el-checkbox></el-checkbox-group></el-form-item>
        <el-form-item label="现场附件"><el-upload v-model:file-list="feedbackFiles" action="#" :auto-upload="false" multiple :limit="5"><el-button :icon="Upload">选择附件</el-button><template #tip><span class="el-upload__tip"> 提交时上传，支持现场照片或记录文件</span></template></el-upload></el-form-item>
        <div class="risk-confirm-box"><el-form-item label="是否执行过高风险操作"><el-switch v-model="feedback.high_risk_executed" active-text="是" inactive-text="否" /></el-form-item><el-form-item v-if="feedback.high_risk_executed" label="技术确认人" required><el-input v-model.trim="feedback.technical_confirmer" placeholder="请输入授权技术确认人姓名" /></el-form-item></div>
        <el-form-item class="submit-review"><el-checkbox v-model="feedback.submit_for_review">将实际原因与步骤提交为候选知识，进入审核流程</el-checkbox></el-form-item>
      </el-form>
      <template #footer><el-button @click="feedbackVisible = false">取消</el-button><el-button type="primary" :loading="feedbackSubmitting" @click="submitFeedback">提交反馈{{ feedback.submit_for_review ? '并送审' : '' }}</el-button></template>
    </el-dialog>
  </div>
</template>

<style scoped>
.diagnosis-grid { display: grid; grid-template-columns: minmax(340px, .8fr) minmax(480px, 1.2fr); gap: 16px; align-items: start; }
.input-panel { position: sticky; top: 82px; }
.required-note { color: #9fb3c8; font-size: 10px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; column-gap: 12px; }
.input-panel :deep(.el-form-item) { margin-bottom: 15px; }
.input-panel :deep(.el-form-item__label) { margin-bottom: 5px; line-height: 1.4; }
.screenshot-upload :deep(.el-upload--picture-card) { width: 82px; height: 82px; display: flex; flex-direction: column; }
.screenshot-upload :deep(.el-upload-list--picture-card .el-upload-list__item) { width: 82px; height: 82px; }
.upload-copy { margin-top: 4px; font-size: 10px; }
.analyze-button { width: 100%; display: flex; gap: 8px; margin-top: 4px; }
.diagnosis-error { margin-bottom: 12px; }
.input-footnote { display: flex; align-items: flex-start; gap: 6px; margin-top: 12px; color: #829ab1; font-size: 10px; line-height: 1.6; }
.input-footnote .el-icon { margin-top: 2px; flex-shrink: 0; }
.result-column { min-width: 0; display: flex; flex-direction: column; gap: 14px; }
.result-column .panel + .panel { margin-top: 0; }
.initial-state, .analysis-loading { min-height: 430px; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 38px; text-align: center; }
.initial-icon, .loading-visual { width: 68px; height: 68px; display: grid; place-items: center; border: 1px solid #c9e2e5; border-radius: 18px; color: #087f8c; background: linear-gradient(135deg, #effafa, #e3f2f4); font-size: 30px; box-shadow: 0 8px 20px rgba(8,127,140,.07); }
.initial-state h2, .analysis-loading h2 { margin: 20px 0 8px; color: #243b53; font-size: 18px; }
.initial-state > p, .analysis-loading > p { max-width: 400px; margin: 0; color: #829ab1; font-size: 12px; line-height: 1.8; }
.process-hints { display: flex; align-items: center; gap: 9px; margin-top: 35px; color: #627d98; font-size: 10px; }
.process-hints span { display: flex; align-items: center; gap: 5px; white-space: nowrap; }
.process-hints i { color: #087f8c; font: normal 700 10px Consolas, monospace; }
.process-hints b { width: 18px; height: 1px; background: #d9e2ec; }
.session-summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 11px 15px; }
.session-main, .session-device { display: flex; align-items: center; gap: 8px; }
.session-label, .session-device { color: #829ab1; font-size: 11px; }
.session-main strong { color: #486581; font-size: 12px; }
.session-device i { color: #bcccdc; font-style: normal; }
.chat-panel, .follow-up-panel { min-width: 0; }
.chat-history { max-height: 420px; overflow-y: auto; overflow-x: hidden; padding: 12px 16px; }
.chat-turn + .chat-turn { margin-top: 12px; padding-top: 12px; border-top: 1px solid #e8eef1; }
.chat-turn-heading { margin-bottom: 8px; color: #829ab1; font-size: 10px; font-weight: 600; }
.message-row { display: flex; min-width: 0; }
.message-row + .message-row { margin-top: 8px; }
.message-row.user { justify-content: flex-end; }
.message-row.assistant { justify-content: flex-start; }
.message-bubble { min-width: 0; max-width: 88%; padding: 9px 11px; border: 1px solid #e1e9ed; border-radius: 8px; background: #f8fafc; transition: border-color .2s, box-shadow .2s; }
.message-row.user .message-bubble { border-color: #cce3e6; background: #eff8f9; }
.message-row.is-selected .message-bubble { border-color: #159aa4; box-shadow: 0 0 0 2px rgba(21, 154, 164, .1); }
.message-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.message-meta strong { color: #334e68; font-size: 11px; }
.message-meta time { color: #9fb3c8; font-size: 10px; }
.message-content, .message-clarification, .message-error, .message-empty { margin: 7px 0 0; font-size: 12px; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; word-break: break-word; }
.message-content { color: #486581; }
.message-row.user .message-content { color: #173f4c; }
.message-clarification { padding: 7px 9px; border-left: 2px solid #159aa4; color: #176b73; background: #edf8f8; }
.message-progress { display: flex; align-items: center; gap: 6px; margin-top: 7px; color: #829ab1; font-size: 11px; }
.message-error { color: #b42318; }
.message-empty { color: #829ab1; }
.message-actions { display: flex; justify-content: flex-end; margin-top: 8px; }
.follow-up-panel .panel-body { padding-top: 12px; }
.follow-up-footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; margin-top: 10px; }
.follow-up-footer > span { flex: 1; min-width: 180px; color: #829ab1; font-size: 10px; line-height: 1.6; }
.follow-up-footer .el-button { flex-shrink: 0; }
.result-panel { overflow: visible; }
.result-topline { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 15px 18px; color: #fff; border-radius: 9px 9px 0 0; background: linear-gradient(105deg, #102a43, #153e52); }
.result-topline .eyebrow { color: #5fc4ca; font-size: 9px; }
.result-topline h2 { margin: 4px 0 0; font-size: 17px; }
.result-tags { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
.result-body { min-width: 0; padding-top: 13px; overflow-wrap: anywhere; }
.result-section { padding: 16px 0; border-bottom: 1px solid #e8eef1; }
.result-section:first-of-type { padding-top: 4px; }
.result-section:last-of-type { border-bottom: 0; }
.section-heading { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.section-heading > span { color: #0b8d98; font: 700 10px Consolas, monospace; }
.section-heading h3 { margin: 0; color: #243b53; font-size: 14px; }
.section-heading small { margin-left: auto; color: #9fb3c8; font-size: 10px; font-weight: 400; }
.fault-identification { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px; border-left: 3px solid #159aa4; background: #f2f9fa; }
.fault-identification strong { color: #173f4c; font-size: 15px; }
.fault-identification p { flex-basis: 100%; margin: 2px 0 0; color: #627d98; font-size: 12px; line-height: 1.7; }
.similar-list { display: flex; flex-direction: column; gap: 8px; }
.similar-item { display: flex; align-items: center; gap: 10px; padding: 11px; border: 1px solid #e1e9ed; border-radius: 7px; background: #fbfcfd; }
.similar-rank { flex: 0 0 26px; color: #9fb3c8; font: 700 11px Consolas, monospace; }
.similar-content { flex: 1; min-width: 0; }
.similar-title, .similar-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.similar-title strong { color: #334e68; font-size: 12px; }
.similarity { margin-left: auto; color: #087f8c; font-size: 10px; }
.similar-meta { margin-top: 6px; color: #829ab1; font-size: 10px; }
.similar-content p { margin: 6px 0 0; color: #627d98; font-size: 11px; line-height: 1.5; }
.safety-notice { margin-top: 4px; padding: 11px 13px; border: 1px solid #efc6a0; border-radius: 7px; background: #fff9f1; }
.safety-notice > div { display: flex; align-items: center; gap: 6px; color: #a94e10; font-size: 12px; }
.safety-notice p { margin: 7px 0 0; color: #8a4b21; font-size: 12px; line-height: 1.6; }
.source-list { display: flex; flex-direction: column; gap: 7px; }
.source-list button { width: 100%; display: flex; align-items: flex-start; gap: 10px; padding: 10px; border: 1px solid #e1e9ed; border-radius: 6px; color: #627d98; background: #fff; text-align: left; cursor: pointer; }
.source-list button:hover { border-color: #8ac6cb; background: #f5fbfb; }
.supplementary-item { padding: 10px 12px; border: 1px solid #e1e9ed; border-radius: 6px; background: #fbfdfd; }
.supplementary-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.supplementary-meta strong { color: #334e68; font-size: 12px; }
.supplementary-meta span { color: #829ab1; font-size: 11px; }
.supplementary-item p { margin: 7px 0 0; color: #627d98; font-size: 12px; line-height: 1.65; }
.document-icon { flex: 0 0 28px; width: 28px; height: 28px; display: grid; place-items: center; color: #087f8c; background: #eaf6f6; border-radius: 5px; }
.source-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.source-copy strong { color: #334e68; font-size: 12px; }
.source-copy small { margin-top: 4px; color: #829ab1; font-size: 10px; }
.source-copy p { display: -webkit-box; overflow: hidden; margin: 6px 0 0; color: #627d98; font-size: 11px; line-height: 1.6; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.source-arrow { align-self: center; }
.result-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 6px -17px -17px; padding: 13px 17px; border-top: 1px solid #e1e9ed; border-radius: 0 0 10px 10px; background: #f6f9fa; }
.result-actions > div { display: flex; align-items: center; gap: 6px; color: #627d98; font-size: 11px; }
.feedback-history .panel-body { padding-top: 10px; padding-bottom: 10px; }
.feedback-record { display: flex; align-items: flex-start; flex-wrap: wrap; gap: 8px; padding: 7px 0; color: #486581; font-size: 12px; }
.feedback-record > span { flex: 1; min-width: 0; line-height: 1.65; overflow-wrap: anywhere; }
.feedback-record small { flex-shrink: 0; color: #9fb3c8; }
.empty-detail { max-width: 440px; margin: 0 auto 16px; color: #829ab1; font-size: 12px; line-height: 1.7; }
.feedback-alert { margin-bottom: 16px; }
.feedback-grid { display: grid; grid-template-columns: 1.5fr 1fr; gap: 15px; }
.feedback-grid :deep(.el-input-number) { width: 100%; }
.risk-confirm-box { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 4px 12px 0; border: 1px solid #efd9bd; border-radius: 7px; background: #fffaf3; }
.submit-review { margin-bottom: 0; }
@media (max-width: 1200px) { .diagnosis-grid { grid-template-columns: minmax(320px, .85fr) minmax(400px, 1.15fr); } .session-device { display: none; } }
@media (max-width: 980px) { .diagnosis-grid { grid-template-columns: 1fr; } .input-panel { position: static; } .initial-state, .analysis-loading { min-height: 300px; } }
@media (max-width: 600px) {
  .form-grid, .feedback-grid, .risk-confirm-box { grid-template-columns: 1fr; gap: 0; }
  .result-topline, .result-actions { align-items: flex-start; flex-direction: column; }
  .result-tags { justify-content: flex-start; }
  .similar-item { align-items: flex-start; flex-wrap: wrap; }
  .similar-item > .el-button { margin-left: 0; }
  .similar-rank, .section-heading small { display: none; }
  .process-hints { gap: 5px; }
  .process-hints b { width: 8px; }
  .chat-history { padding: 10px; }
  .message-bubble { max-width: 100%; }
  .follow-up-footer { align-items: stretch; flex-direction: column; }
  .follow-up-footer > span { min-width: 0; }
  .follow-up-footer .el-button { width: 100%; }
}
</style>
